# Index the rulebook and API text snapshots in the same local Chroma collection.
import argparse
import traceback
from pathlib import Path

import chromadb

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "corpus"
API_DATA = ROOT.parent / "api" / "data"
DB_PATH = ROOT / "chroma_db"
MAX_CHARS = 1500
WINDOW, OVERLAP = 1000, 100


def window(text):
    """Cut an oversized paragraph into overlapping windows without splitting words if possible."""
    pieces, start = [], 0
    while start < len(text):
        end = min(start + WINDOW, len(text))
        if end < len(text):
            space = text.rfind(" ", start + OVERLAP, end)
            end = space if space != -1 else end
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return [p for p in pieces if p]


def make_chunks(corpus=CORPUS, api_data=API_DATA):
    """Return IDs, documents and metadata from both folders; API files stay in api/."""
    ids, chunks, sources = [], [], []
    for folder, source_type in ((Path(corpus), "rulebook"), (Path(api_data), "api")):
        for doc in sorted(folder.glob("*.md")) + sorted(folder.glob("*.txt")):
            paragraphs = [p.strip() for p in doc.read_text(encoding="utf-8").split("\n\n") if p.strip()]
            # The API exporter puts endpoint and retrieval time in the first paragraph.
            # Repeat it in each retrieved chunk so the model knows the date of the data.
            provenance = paragraphs[0] if source_type == "api" and paragraphs and paragraphs[0].startswith("Source:") else ""
            for i, paragraph in enumerate(paragraphs):
                if provenance and i == 0 and len(paragraphs) > 1:
                    continue  # do not retrieve a bare URL instead of hockey facts
                pieces = [paragraph] if len(paragraph) <= MAX_CHARS else window(paragraph)
                for j, piece in enumerate(pieces):
                    # Retain original rulebook IDs; namespace API IDs to avoid collisions.
                    prefix = f"api-{doc.stem}" if source_type == "api" else doc.stem
                    chunk_id = f"{prefix}-{i}" if len(pieces) == 1 else f"{prefix}-{i}-{j}"
                    ids.append(chunk_id)
                    chunks.append(f"{piece}\n{provenance}" if provenance and piece != provenance else piece)
                    sources.append({"source": doc.name, "source_type": source_type})
    return ids, chunks, sources


def build_index(api_data=API_DATA):
    ids, chunks, sources = make_chunks(api_data=api_data)
    rule_count = sum(s["source_type"] == "rulebook" for s in sources)
    api_count = len(chunks) - rule_count
    if not rule_count:
        raise RuntimeError(f"No rulebook chunks found in {CORPUS}; index unchanged.")
    if not api_count:
        print(f"WARNING: No API text files found in {api_data}. Run api/fetch_nhl_api.py first for a combined index.")
    try:
        client = chromadb.PersistentClient(path=str(DB_PATH))
        collection = client.get_or_create_collection("notes")
        # Upsert first, then remove chunks that no longer exist in either source.
        # This prevents duplicate/obsolete records after a snapshot changes or shrinks.
        for k in range(0, len(chunks), 500):
            collection.upsert(ids=ids[k:k + 500], documents=chunks[k:k + 500], metadatas=sources[k:k + 500])
        stale_ids = sorted(set(collection.get(include=[])["ids"]) - set(ids))
        for k in range(0, len(stale_ids), 500):
            collection.delete(ids=stale_ids[k:k + 500])
    except Exception as e:
        print("[index:build_index]", e)
        traceback.print_exc()
        raise
    print(f"Indexed {len(chunks)} chunks in notes: {rule_count} rulebook, {api_count} API.")
    print(f"Removed {len(stale_ids)} obsolete chunks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__ or "Index NHL rules and API data.")
    parser.add_argument("--api-data", type=Path, default=API_DATA, help="API text folder (default: api/data).")
    build_index(api_data=parser.parse_args().api_data)
