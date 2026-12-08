# NHL Rules Q&A: Streamlit front end

A Streamlit page for the local RAG agent over the NHL Official Rules 2026-27.
Type a hockey rules question and get an answer plus the passages it was drawn from.

## How it connects to the backend

There is no web server or API. `streamlit_app.py` imports `rag_agent.py` and calls it in-process:

| Step | What the front end does |
|---|---|
| Load | `import rag_agent` gives `agent` and `collection`. Importing runs no query. |
| Guard | `collection.query(..., n_results=1)` gets the distance to the closest chunk. If it is above the cutoff, the question is treated as off-topic and the model is never called. |
| Ask | `agent.run_sync(question, usage_limits=UsageLimits(request_limit=4))` |
| Answer | `result.output` |
| Sources | The `search_notes` tool returns `[source-file.txt] passage` blocks. The app reads them from the `tool-return` parts of `result.all_messages()`. |

## Files

```
project-root/
├── streamlit_app.py   <- the front end (this file)
├── rag_agent.py       <- backend: Pydantic AI agent + Chroma search tool
├── index.py           <- builds chroma_db/ from corpus/
├── build_corpus.py    <- builds corpus/ from the rules PDF
├── requirements.txt
└── chroma_db/         <- generated, not committed
```

Run everything from the project root. `rag_agent.py` opens `chroma_db` as a relative path.

## Requirements

- Python 3 and macOS or Linux
- [Ollama](https://ollama.com) installed and running, with `qwen2.5:3b` pulled
- Poppler (`brew install poppler`), only if you need to build `corpus/`
- Packages from `requirements.txt`: `pydantic-ai-slim[openai]==2.54.0`, `chromadb==1.5.9`, `streamlit`

## Setup

```bash
cd /path/to/project-root
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r requirements.txt

ollama pull qwen2.5:3b                        # the Ollama app must be running
python3 build_corpus.py 2026-27Rules-1.pdf    # skip if corpus/ exists
python3 index.py                              # skip if chroma_db/ exists
```

Check the backend before the UI:

```bash
python3 rag_agent.py "How tall can the boards around an NHL rink be?"
```

## Run

```bash
python3 -m streamlit run streamlit_app.py
```

Open http://localhost:8501. Keep the Terminal window open while you use the app.
If the port is taken, add `--server.port 8502`.

### Demo mode (no Ollama or Chroma)

Previews the layout with canned answers. Any question containing "football" triggers the off-topic message.

```bash
FRONTEND_DEMO=1 python3 -m streamlit run streamlit_app.py
```

## Configuration

| Setting | Where | Default |
|---|---|---|
| Model name | `MODEL` env var | `qwen2.5:3b` |
| Ollama URL | `BASE_URL` env var | `http://localhost:11434/v1` |
| Relevance cutoff | Sidebar slider | `1.1` (a placeholder, see below) |
| Demo mode | `FRONTEND_DEMO=1` | off |

Example: `BASE_URL=http://other-host:11434/v1 python3 -m streamlit run streamlit_app.py`

## What the page shows

- **Answer:** the model's reply. A "could not find that in your notes" reply is shown as a yellow warning.
- **Best match distance:** how close the closest chunk is to the question. Smaller is closer.
- **Sources:** the source files and an expandable list of the retrieved passages.
  These are the passages the agent *retrieved*, not necessarily the ones it used.
- **Off-topic message:** shown when the best distance is above the cutoff, e.g. for football questions.

## Off-topic handling

Two layers:

1. **Distance guard (front end).** Questions whose best chunk is farther than the cutoff are rejected before the model runs.
2. **Agent prompt (backend).** The agent is told to answer only from retrieved passages and otherwise say "I could not find that in your notes."

Chroma always returns three passages, even for unrelated questions, and a 3B model can ignore its prompt. That is why the guard exists. Hockey questions the rulebook doesn't cover, such as the salary cap, pass the guard and rely on the agent's refusal.

**Calibrating the cutoff.** The default of 1.1 is a guess. To set it:

1. Ask the three golden questions and note each "Best match distance".
2. Ask a few off-topic questions ("Who won the Super Bowl?", "Best pasta recipe?") and note those distances.
3. Set the slider between the highest in-scope value and the lowest off-topic value, then change the default in `streamlit_app.py`.

If the two groups overlap, a distance cutoff alone isn't enough.

## Manual test checklist

| Question | Expected |
|---|---|
| How tall can the boards around an NHL rink be? | 40 to 48 inches, ideal 42. Source: `section01-playing-area.txt` |
| A team is killing a minor penalty and the other team scores. What happens to the penalty? | Rule 16.2 behavior. Source: `section04-types-of-penalties.txt` |
| What is the salary cap for the 2026-27 season? | "I could not find that in your notes" warning |
| Who won the Super Bowl? | Off-topic message, no model call |
| (empty submit) | "Type a question first." |

## Troubleshooting

| Symptom | Fix |
|---|---|
| localhost won't open | Streamlit must be running in an open Terminal. Read its output. Try `python3 -m streamlit run ...` and `http://127.0.0.1:8501`. |
| `No module named streamlit` | Run `source .venv/bin/activate`, then `python3 -m pip install streamlit`. |
| "Could not load the backend" | Launch from the project root, and make sure `chroma_db/` exists. |
| "The Chroma collection is empty" | Run `build_corpus.py`, then `index.py`. |
| "The agent failed" | Start Ollama and run `ollama pull qwen2.5:3b`. |
| Sources section is empty | Run `python3 rag_agent.py "your question"` and check the `[tool result]` lines. Each passage must start with `[file.txt] `. |

## Known limitations

- The API snapshots from `api/fetch_nhl_api.py` are not indexed unless copied into `corpus/`. The agent's prompt also says the notes are the rulebook only.
- Re-running `index.py` uses `upsert`. If a corpus file shrinks or is removed, its old chunks stay in `chroma_db` until the folder is deleted.
- Retrieval is fixed at 3 passages, which is tight for multi-part rules.