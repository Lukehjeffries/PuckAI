# Inspect retrieval from both indexed sources without calling Ollama.
import sys
from pathlib import Path

import chromadb
from retrieval import search_passages

collection = chromadb.PersistentClient(path=str(Path(__file__).resolve().parent / "chroma_db")).get_or_create_collection("notes")
question = " ".join(sys.argv[1:]) or "How tall can the boards around the rink be?"
for text, meta, distance in search_passages(collection, question):
    print(f"[{meta['source']}] (distance {distance:.3f})\n{text}\n")
