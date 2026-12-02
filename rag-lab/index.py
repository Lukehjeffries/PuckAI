# index.py: split every document in corpus/ into paragraphs and store them in a local Chroma collection.
import traceback
from pathlib import Path

import chromadb

CORPUS = Path("corpus")
MAX_CHARS = 1500      # a paragraph longer than this is cut into windows (see window())
WINDOW, OVERLAP = 1000, 100


def window(text):
    """Cut an oversized paragraph into windows of up to WINDOW characters, each repeating the last
    OVERLAP characters of the one before.  Each cut backs up to a space so no word is split."""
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


def make_chunks():
    """Return (ids, chunks, sources) for every .md and .txt file in corpus/."""
    ids, chunks, sources = [], [], []
    for doc in sorted(CORPUS.glob("*.md")) + sorted(CORPUS.glob("*.txt")):
        text = doc.read_text(encoding="utf-8")
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        for i, paragraph in enumerate(paragraphs):
            pieces = [paragraph] if len(paragraph) <= MAX_CHARS else window(paragraph)
            for j, piece in enumerate(pieces):
                ids.append(f"{doc.stem}-{i}" if len(pieces) == 1 else f"{doc.stem}-{i}-{j}")
                chunks.append(piece)
                sources.append({"source": doc.name})
    return ids, chunks, sources


def build_index():
    try:
        client = chromadb.PersistentClient(path="chroma_db")      # a folder on disk; nothing leaves your machine
        collection = client.get_or_create_collection("notes")
    except Exception as e:
        print("[index:build_index:open]", e)
        traceback.print_exc()
        raise
    ids, chunks, sources = make_chunks()
    if not chunks:
        print("Indexed 0 chunks: no .md or .txt files in corpus/.")
        return
    try:
        for k in range(0, len(chunks), 500):                      # batches keep each call small
            collection.upsert(ids=ids[k:k + 500], documents=chunks[k:k + 500], metadatas=sources[k:k + 500])
    except Exception as e:
        print("[index:build_index]", e)
        traceback.print_exc()
        raise
    print(f"Indexed {len(chunks)} chunks from {len(set(s['source'] for s in sources))} files.")


if __name__ == "__main__":
    build_index()
