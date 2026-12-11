# PuckAI

One local RAG index for the NHL Official Rules 2026-2027 and NHL API snapshots.

## Run from the repository root (Windows PowerShell)

With Python 3 and Ollama installed:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r rag-lab/requirements.txt -r Frontend/requirements.txt tzdata
ollama pull qwen2.5:3b
.\.venv\Scripts\python.exe api/fetch_nhl_api.py
.\.venv\Scripts\python.exe rag-lab/index.py
```

The rulebook text is already included in `rag-lab/corpus/`; no PDF or PDF extraction is needed. On macOS/Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`.

The API script writes its existing text files to `api/data/`. The index reads that directory directly, along with `rag-lab/corpus/`, and stores both sources in the existing `notes` collection under `rag-lab/chroma_db/`. No manual copying is necessary. A successful index run prints separate rulebook and API chunk counts. The supplied database initially contains the original rulebook index; run the two commands above to populate it with actual API data and updated metadata.

### Test it

```powershell
.\.venv\Scripts\python.exe rag-lab/check_retrieval.py "Who leads the NHL in goals?"
.\.venv\Scripts\python.exe rag-lab/rag_agent.py "How tall can the boards around the rink be?"
.\.venv\Scripts\python.exe rag-lab/rag_agent.py "Who leads the NHL in goals?"
.\.venv\Scripts\python.exe rag-lab/rag_agent.py "Who leads the NHL in goals and how long is a minor penalty?"
```

The first command inspects retrieved passages without using Ollama. The next three test rules, API data and a question involving both sources. The expected API answer depends on the downloaded snapshot. The agent should cite the rulebook section or API file for each fact and give the retrieval date for time-sensitive API answers.

### Optional frontend

```powershell
.\.venv\Scripts\python.exe -m streamlit run Frontend/streamlit_app.py
```

### Refresh API data

Re-run `api/fetch_nhl_api.py` and then `rag-lab/index.py`. The index updates matching chunks and removes chunks whose source files or paragraphs no longer exist. The exporter overwrites successfully fetched files; it can retain older files from previous runs (for example previous spotlight players or failed endpoints). Check the reported failures and per-file retrieval dates. If you want only a clean new snapshot, export into a new empty directory with `--out` and index that directory using `--api-data` (example below). Do not treat indexed snapshots as live results.

```powershell
.\.venv\Scripts\python.exe api/fetch_nhl_api.py --out api/fresh-data
.\.venv\Scripts\python.exe rag-lab/index.py --api-data api/fresh-data
```

For a custom directory, pass the same `--api-data` argument each time you rebuild the index. The agent always opens the same combined database.

### Offline wiring tests

`python rag-lab/test_integration.py` tests chunking, source metadata, same-collection insertion, obsolete chunk cleanup and source-balanced retrieval with temporary fixture files and a simulated Chroma collection. It does not validate real embeddings, live NHL requests or Ollama answers.
