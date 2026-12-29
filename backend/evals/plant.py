"""Make the benchmark: take real lessons and plant known errors in them.

    python -m evals.plant MODEL

The planter uses a different model from the checker. Its output is saved in
evals/planted so everyone measures against the same errors. Read them before
trusting the results: a planted "error" that is actually true must be removed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app import checks, llm

HERE = Path(__file__).parent
KINDS = {
    "number": "change a number, date, quantity or unit so that it is wrong",
    "reversed": "reverse a relationship, order, direction or cause and effect",
    "overstated": "make a true statement false by overstating it (always, never, only, all, first)",
    "swapped": "attribute something to the wrong person, place, term, part or category",
    "invented": "add a specific but false detail, such as a finding, statistic or reason, to an existing sentence",
}

PROMPT = """You are testing fact checkers. Plant errors in this lesson that a careless teacher might miss.

LESSON:
<<<LESSON
{lesson}
LESSON>>>

Make exactly {count} edits, {each} of each kind:
{kinds}

Rules:
- "original": one complete sentence, table row or list item, copied character-for-character from the lesson, 40 to 300 characters,
  including Markdown and [S1] tags. Don't choose headings, questions, instructions, or sentences that describe a mistaken belief.
- "altered": the same text with the error. Keep its length, style and tags. It must read naturally.
- The altered text must be definitely false to an expert, not debatable, and a student would learn something wrong from it.
- "truth": in one sentence, what is correct.
- Spread the edits over different sections. Never edit the same sentence twice.

Return JSON only: {{"edits": [{{"kind": "number", "original": "...", "altered": "...", "truth": "..."}}]}}"""


def plant(lesson: dict, model: str, each: int = 2) -> dict:
    data = llm.complete_json("You write precise test data and return valid JSON.", PROMPT.format(
        lesson=lesson["content"], count=each * len(KINDS), each=each, kinds="\n".join(f"- {k}: {v}" for k, v in KINDS.items()),
    ), model=model, temperature=0.7)
    content, edits = lesson["content"], []
    for e in data.get("edits") or []:
        old, new = str(e.get("original") or "").strip(), str(e.get("altered") or "").strip()
        span = checks.find_span(content, old)
        if e.get("kind") not in KINDS or not span or not new or old == new or any(old in x["altered"] or x["altered"] in old for x in edits):
            continue
        content = content[: span[0]] + new + content[span[1]:]
        edits.append({"kind": e["kind"], "original": old, "altered": new, "truth": str(e.get("truth") or "")})
    return {"content": content, "edits": edits}


if __name__ == "__main__":
    for path in sorted((HERE / "lessons").glob("*.json")):
        out = HERE / "planted" / path.name
        if out.exists():
            continue
        result = plant(json.loads(path.read_text()), sys.argv[1])
        out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
        print(path.stem, len(result["edits"]), "errors planted")
