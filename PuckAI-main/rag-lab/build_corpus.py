# build_corpus.py: turn the NHL rulebook PDF into a folder of .txt files, one per section, with one
# paragraph per sub-rule and its "Rule N - Title" heading folded in.  Run once, before index.py.
import re
import subprocess
import sys
import traceback
from pathlib import Path

PDF = Path(sys.argv[1] if len(sys.argv) > 1 else "2026-27Rules-1.pdf")
OUT = Path("corpus")

# (file stem, first PDF page, last PDF page); the index (pages 172-221) is skipped on purpose.
PARTS = [
    ("section01-playing-area", 12, 16), ("section02-teams", 17, 21),
    ("section03-equipment", 22, 37), ("section04-types-of-penalties", 38, 61),
    ("section05-officials", 62, 83), ("section06-physical-infractions", 84, 96),
    ("section07-restraining-infractions", 97, 101), ("section08-stick-infractions", 102, 104),
    ("section09-other-infractions", 105, 123), ("section10-game-flow", 124, 147),
    ("reference-tables", 148, 171), ("glossary", 222, 232),
]
NOISE = re.compile(r"^(NATIONAL HOCKEY LEAGUE(\s+OFFICIAL RULES 2026-2027)?|OFFICIAL RULES 2026-2027|"
                   r"Previous Page(\s+Table of Contents\s+Next Page)?|Next Page|"
                   r"Table of Contents|SECTION \d+ [–-] .*|\d{1,3}|[ivx]+)$", re.I)
RULE_HEAD = re.compile(r"^Rule \d+ [–-] .+")
SUBRULE = re.compile(r"^\d{1,3}\.\d{1,2}\s+\S")


def page_text(page, layout):
    """Layout mode keeps each rule number on the same line as its text; tables read better without it."""
    flags = ["-layout"] if layout else []
    try:
        return subprocess.run(["pdftotext", *flags, "-f", str(page), "-l", str(page), str(PDF), "-"],
                              capture_output=True, text=True, check=True).stdout
    except Exception as e:
        print("[build_corpus:page_text]", page, e)
        traceback.print_exc()
        raise


def to_paragraphs(lines):
    """Rule-numbered text: one paragraph per sub-rule.  Other text: blocks of about 800 characters."""
    heading, blocks, cur = "", [], []
    def flush():
        if cur:
            text = " ".join(cur).strip()
            blocks.append((heading + "\n" + text) if heading else text)
            cur.clear()
    numbered = sum(1 for l in lines if SUBRULE.match(l)) >= 5
    for line in lines:
        if RULE_HEAD.match(line):
            flush(); heading = line
        elif numbered and SUBRULE.match(line):
            flush(); cur.append(line)
        else:
            cur.append(line)
            if not numbered and sum(len(c) for c in cur) > 800 and line.endswith((".", ":")):
                flush()
    flush()
    return blocks


def main():
    OUT.mkdir(exist_ok=True)
    for stem, first, last in PARTS:
        lines = []
        for page in range(first, last + 1):
            for raw in page_text(page, layout=stem.startswith('section')).splitlines():
                line = raw.strip()
                if line and not NOISE.match(line):
                    lines.append(line)
        blocks = to_paragraphs(lines)
        (OUT / f"{stem}.txt").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        print(f"{stem}: {len(blocks)} paragraphs")


if __name__ == "__main__":
    main()
