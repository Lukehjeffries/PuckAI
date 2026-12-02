# run_golden.py: run the three golden questions and save each full run under runs/.
import subprocess
import sys
from pathlib import Path

QUESTIONS = [
    "How tall can the boards around an NHL rink be?",
    "A team is killing a minor penalty and the other team scores. What happens to the penalty?",
    "What is the salary cap for the 2026-27 season?",
]

Path("runs").mkdir(exist_ok=True)
for i, q in enumerate(QUESTIONS, 1):
    print(f"=== Q{i}: {q}")
    result = subprocess.run([sys.executable, "rag_agent.py", q], capture_output=True, text=True)
    output = f"=== Q{i}: {q}\n{result.stdout}{result.stderr}"
    Path(f"runs/q{i}.txt").write_text(output, encoding="utf-8")
    print(output)