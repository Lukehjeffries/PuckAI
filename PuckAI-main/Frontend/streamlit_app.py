# streamlit_app.py: Streamlit front end for the NHL rules and API data RAG agent.
# Run from the repository root: python -m streamlit run Frontend/streamlit_app.py
# Set FRONTEND_DEMO=1 to preview the layout with canned answers (no Ollama or Chroma needed).
import os
import re
import sys
import importlib
from pathlib import Path
import traceback

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rag-lab"))

st.set_page_config(page_title="NHL Rules & Data Q&A", page_icon="🏒")

DEMO = os.environ.get("FRONTEND_DEMO") == "1"
REFUSAL = "could not find that in your notes"
OFF_TOPIC_MSG = ("This assistant answers questions about the NHL rulebook and indexed NHL API data. "
                 "Try a hockey rules, team, player or statistics question.")
PASSAGE_SPLIT = re.compile(r"\n\n(?=\[[^\]\n]+\.(?:txt|md)\] )")
PASSAGE_HEAD = re.compile(r"^\[([^\]\n]+\.(?:txt|md))\] (.*)$", re.DOTALL)


@st.cache_resource(show_spinner="Loading the agent and the Chroma index...")
def load_backend():
    if DEMO:
        return None
    # rag_agent is loaded from the rag-lab directory added to sys.path above.
    return importlib.import_module("rag_agent")


def parse_passages(tool_content: str):
    passages = []
    for block in PASSAGE_SPLIT.split(tool_content.strip()):
        m = PASSAGE_HEAD.match(block.strip())
        if m:
            passages.append((m.group(1), m.group(2).strip()))
    return passages


def best_distance(question: str):
    """Distance from the question to the closest chunk (smaller = closer match)."""
    if DEMO:
        return 1.6 if "football" in question.lower() else 0.7
    backend = load_backend()
    if not backend.collection.count():
        return None
    res = backend.collection.query(query_texts=[question], n_results=1, include=["distances"])
    dists = res["distances"][0]
    return dists[0] if dists else None


def ask(question: str):
    if DEMO:
        return ("Boards must be not less than 40 and not more than 48 inches above the ice; "
                "the ideal is 42 inches (section01-playing-area.txt).",
                [("section01-playing-area.txt", "Rule 1.3 - Boards\n1.3 The boards shall extend ... (demo text)")])
    from pydantic_ai import UsageLimits
    backend = load_backend()
    result = backend.agent.run_sync(question, usage_limits=UsageLimits(request_limit=6))
    passages, seen = [], set()
    for message in result.all_messages():
        for part in message.parts:
            if part.part_kind == "tool-return" and part.tool_name == "search_notes":
                for src, text in parse_passages(str(part.content)):
                    if (src, text) not in seen:
                        seen.add((src, text))
                        passages.append((src, text))
    return result.output, passages


with st.sidebar:
    st.header("Settings")
    use_cutoff = st.checkbox("Enable relevance cutoff", value=False,
                             help="Optional; calibrate using both rules and API questions.")
    cutoff = st.slider("Relevance cutoff (lower = stricter)", 0.0, 2.0, 1.1, 0.05,
                       help="Questions whose best passage is farther than this are treated as off-topic.")
    if DEMO:
        st.info("Demo mode: canned answers, no Ollama.")

st.title("🏒 NHL Rules & Data Q&A")
st.caption("Answers come from the indexed NHL Official Rules 2026-27 and NHL API snapshots, via a local Ollama model.")

if not DEMO:
    try:
        backend = load_backend()
        if not backend.collection.get(where={"source_type": "api"}, include=[])["ids"]:
            st.warning("API snapshots are not indexed yet. Run `python api/fetch_nhl_api.py` and `python rag-lab/index.py` from the repository root.")
        if backend.collection.count() == 0:
            st.warning("The Chroma collection is empty. Run `python3 build_corpus.py 2026-27Rules-1.pdf` "
                       "and `python3 index.py` first.")
    except Exception as e:
        st.error(f"Could not load the backend: {e}")
        st.code(traceback.format_exc())
        st.stop()

with st.form("ask"):
    question = st.text_input("Your question", placeholder="How tall can the boards around an NHL rink be?")
    submitted = st.form_submit_button("Ask")

if submitted:
    if not question.strip():
        st.info("Type a question first.")
    else:
        q = question.strip()
        try:
            dist = best_distance(q)
            if dist is not None:
                st.caption(f"Best match distance: {dist:.3f}" + (f" (cutoff {cutoff:.2f})" if use_cutoff else ""))
            if use_cutoff and dist is not None and dist > cutoff:
                st.warning(OFF_TOPIC_MSG)
            else:
                with st.spinner("Searching the rulebook and NHL API data..."):
                    answer, passages = ask(q)
                st.subheader("Answer")
                if REFUSAL in answer.lower():
                    st.warning(answer)
                else:
                    st.markdown(answer)

                st.subheader("Sources")
                if passages:
                    files = sorted({src for src, _ in passages})
                    st.write("Files searched: " + ", ".join(f"`{f}`" for f in files))
                    with st.expander("Retrieved passages"):
                        for src, text in passages:
                            st.markdown(f"**{src}**")
                            st.text(text)
                else:
                    st.write("No passages were returned.")
        except Exception as e:
            st.error(f"The agent failed: {e}. Is Ollama running and is qwen2.5:3b pulled?")
            st.code(traceback.format_exc())
