
## Golden questions

| # | Question | Expected answer | File |
|---|----------|-----------------|------|
| 1 | How tall can the boards around an NHL rink be? | Not less than 40 and not more than 48 inches above the ice; the ideal is 42 inches (Rule 1.3). | `section01-playing-area.txt` |
| 2 | A team is killing a minor penalty and the other team scores. What happens to the penalty? | The penalty with the least time on the clock ends automatically, unless the goal was scored on a penalty shot or the penalties are coincidental (Rule 16.2). | `section04-types-of-penalties.txt` |
| 3 | What is the salary cap for the 2026-27 season? | **Not in the files.** The agent should say: I could not find that in your notes. | none |

Questions 1 and 2 are worded differently from the rulebook ("tall" vs "extend ... above the level of the ice";
"killing a penalty" vs "short-handed").


## Reproduce

```
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r requirements.txt        # pydantic-ai-slim[openai]==2.54.0, chromadb==1.5.9
ollama pull qwen2.5:3b                            # model: qwen2.5:3b, temperature 0, seed 42
python3 build_corpus.py 2026-27Rules-1.pdf        # needs poppler's pdftotext; writes corpus/
python3 index.py                                  # writes chroma_db/, prints the chunk count
python3 check_retrieval.py "How tall can the boards around an NHL rink be?"   # search alone, before the agent
.venv\Scripts\python.exe rag_agent.py " "
```
