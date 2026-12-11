# NHL Rules & Data Q&A: Streamlit front end

A Streamlit page for the local RAG agent over the NHL Official Rules 2026-27 and NHL API snapshots.
Type a hockey rules or data question and get an answer plus the passages it was drawn from.

## How it connects to the backend

There is no web server or API. `streamlit_app.py` imports `rag_agent.py` and calls it in-process:

| Step | What the front end does |
|---|---|
| Load | `import rag_agent` gives `agent` and `collection`. Importing runs no query. |
| Guard | `collection.query(..., n_results=1)` gets the distance to the closest chunk. If the optional cutoff is enabled and it is above the cutoff, the question is treated as off-topic and the model is never called. |
| Ask | `agent.run_sync(question, usage_limits=UsageLimits(request_limit=6))` |
| Answer | `result.output` |
| Sources | The `search_notes` tool returns `[source-file.txt] passage` blocks. The app reads them from the `tool-return` parts of `result.all_messages()`. |

## Setup and run

Follow the [repository README](../README.md) to install the RAG and frontend dependencies, fetch the API data, and build the combined index. From the repository root, with your virtual environment active:

```bash
python -m streamlit run Frontend/streamlit_app.py
```

The frontend locates `rag-lab/rag_agent.py` automatically. The backend opens `rag-lab/chroma_db/` regardless of your working directory. Ollama must be running with `qwen2.5:3b` pulled.

Demo mode (`FRONTEND_DEMO=1`) uses canned rulebook answers only and does not exercise actual API retrieval.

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

1. **Optional distance guard (front end; disabled by default until calibrated for both sources).** Questions whose best chunk is farther than the cutoff are rejected before the model runs.
2. **Agent prompt (backend).** The agent is told to answer only from retrieved passages and otherwise say "I could not find that in your notes."

Vector search returns nearest passages even for unrelated questions, and a 3B model can ignore its prompt. That is why the guard exists. Hockey questions the rulebook doesn't cover, such as the salary cap, pass the guard and rely on the agent's refusal.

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
| Who won the Super Bowl? | Agent should refuse; optional calibrated cutoff may reject before model call |
| (empty submit) | "Type a question first." |

## Troubleshooting

| Symptom | Fix |
|---|---|
| localhost won't open | Streamlit must be running in an open Terminal. Read its output. Try `python3 -m streamlit run ...` and `http://127.0.0.1:8501`. |
| `No module named streamlit` | Run `source .venv/bin/activate`, then `python3 -m pip install streamlit`. |
| "Could not load the backend" | Check that `rag-lab/chroma_db/` exists and dependencies are installed. |
| "The Chroma collection is empty" | Run `python rag-lab/index.py` from the repository root. |
| "The agent failed" | Start Ollama and run `ollama pull qwen2.5:3b`. |
| Sources section is empty | Run `python3 rag_agent.py "your question"` and check the `[tool result]` lines. Each passage must start with `[file.txt] `. |

## Known limitations

- API data is a snapshot, not a live feed. Fetch and reindex to refresh.
- The optional relevance cutoff must be calibrated on rulebook and API questions before use.
- Demo mode only illustrates the UI. Actual answers require Chroma and Ollama.
