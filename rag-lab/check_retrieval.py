# check_retrieval.py: scratch file (not submitted).  Prints the three chunks Chroma returns for one question.
import sys
import traceback

import chromadb

try:
    collection = chromadb.PersistentClient(path="chroma_db").get_or_create_collection("notes")
    question = " ".join(sys.argv[1:]) or "How tall can the boards around the rink be?"
    hits = collection.query(query_texts=[question], n_results=3)
    for text, meta in zip(hits["documents"][0], hits["metadatas"][0]):
        print(f"[{meta['source']}] {text[:70]}")
except Exception as e:
    print("[check_retrieval:main]", e)
    traceback.print_exc()
    raise
