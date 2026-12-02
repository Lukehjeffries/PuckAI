# rag_agent.py: a Pydantic AI agent that answers only from your notes, using a search tool over Chroma.
import os
import sys
import traceback

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

import chromadb
from pydantic_ai import Agent, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider

collection = chromadb.PersistentClient(path="chroma_db").get_or_create_collection("notes")

model = OpenAIChatModel(
    os.environ.get("MODEL", "qwen2.5:3b"),
    provider=OllamaProvider(base_url=os.environ.get("BASE_URL", "http://localhost:11434/v1")),
)

agent = Agent(
    model,
    instructions=(
        "You answer questions about the user's notes, which include the NHL Official Rules 2026-2027 "
        "and NHL API data (standings, rosters, leaders, scores, schedule, draft, and player bios). "
        "ALWAYS call search_notes first, before you answer, even if you think you know the answer. "
        "Answer ONLY from the passages it returns, never from what you remember. "
        "Name the source file for each fact you state, for example (section01-playing-area.txt) or (nhl-standings.txt). "
        "If the passages do not contain the answer, say: I could not find that in your notes."
    ),
    model_settings={"temperature": 0.0, "seed": 42},
)


@agent.tool_plain
def search_notes(query: str) -> str:
    """Searches the user's notes and returns the three most relevant passages with their source files.

    Args:
        query: What to search for, in plain words.
    """
    try:
        hits = collection.query(query_texts=[query], n_results=3)
    except Exception as e:
        print("[rag_agent:search_notes]", e)
        traceback.print_exc()
        raise
    return "\n\n".join(f"[{meta['source']}] {text}"
                       for text, meta in zip(hits["documents"][0], hits["metadatas"][0]))


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How tall can the boards around the rink be?"
    try:
        result = agent.run_sync(question, usage_limits=UsageLimits(request_limit=4))
    except Exception as e:
        print("[rag_agent:main]", e)
        traceback.print_exc()
        raise
    for message in result.all_messages():
        for part in message.parts:
            if part.part_kind == "tool-call":
                print(f"  [tool call] {part.tool_name}({part.args})")
            elif part.part_kind == "tool-return":
                print(f"  [tool result] {str(part.content)[:120]!r}")
    print(result.output)
