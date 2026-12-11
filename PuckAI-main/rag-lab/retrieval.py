"""Search both sources within the same Chroma collection."""


def search_passages(collection, query):
    """Reserve results from each source so one corpus cannot crowd out the other."""
    passages = []
    for source_type, limit in (("rulebook", 3), ("api", 5)):
        where = {"source_type": source_type}
        available = len(collection.get(where=where, include=[])["ids"])
        if not available:
            continue
        hits = collection.query(query_texts=[query], n_results=min(limit, available), where=where,
                                include=["documents", "metadatas", "distances"])
        passages.extend(zip(hits["documents"][0], hits["metadatas"][0], hits["distances"][0]))
    # Compatibility with the original rulebook-only index (before running index.py).
    if not passages and collection.count():
        hits = collection.query(query_texts=[query], n_results=min(3, collection.count()),
                                include=["documents", "metadatas", "distances"])
        passages.extend(zip(hits["documents"][0], hits["metadatas"][0], hits["distances"][0]))
    return sorted(passages, key=lambda passage: passage[2])
