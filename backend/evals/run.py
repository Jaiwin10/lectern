"""Measure a fact checker against the planted errors.

    python -m evals.run NAME CHECKER MODEL      CHECKER is "sampled" (the first version) or "every_claim"

Caught: the checker marked a passage that contains the planted error.
Other flags: marks on passages we didn't touch. Some are false alarms and some are real faults in the
AI-written lesson, so they are counted but not called wrong.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app import checks, llm, verify
from evals import baseline

HERE = Path(__file__).parent


def every_claim(lesson: dict, content: str, model: str) -> list[str]:
    return [c["excerpt"] for c in verify.claims(lesson, content, model) if c["verdict"] not in verify.SOUND or c.get("wrong_citations")]


CHECKERS = {"sampled": baseline.check, "every_claim": every_claim}


def keep_answers(folder: Path) -> None:
    """Save each finished answer, so a run stopped by a free limit continues where it was. Every question is
    still answered once, by the model named, and never by an answer from another run."""
    ask = llm.complete_json
    folder.mkdir(parents=True, exist_ok=True)

    def kept(system: str, prompt: str, **options: Any) -> dict:
        path = folder / f"{hashlib.sha256(json.dumps([system, prompt, options], sort_keys=True, default=str).encode()).hexdigest()[:32]}.json"
        if path.exists():
            return json.loads(path.read_text())
        answer = ask(system, prompt, **options)
        path.write_text(json.dumps(answer, ensure_ascii=False))
        return answer

    llm.complete_json = kept


def score(content: str, edits: list[dict], flagged: list[str]) -> dict:
    spans = [s for f in flagged if (s := checks.find_span(content, f))]
    hit = set()
    results = []
    for e in edits:
        at = checks.find_span(content, e["altered"])
        overlap = [s for s in spans if at and s[0] < at[1] and at[0] < s[1]]
        hit.update(overlap)
        results.append({**e, "caught": bool(overlap)})
    return {"edits": results, "other_flags": len(set(spans) - hit),
            "other_passages": [content[a:b] for a, b in sorted(set(spans) - hit)]}


def main(name: str, checker: str, model: str) -> None:
    llm.PURE = True  # exactly this model, with nothing remembered
    out = HERE / "runs" / f"{name}.json"
    keep_answers(HERE / "runs" / ".unfinished" / name)
    done = json.loads(out.read_text()) if out.exists() else {"checker": checker, "model": model, "lessons": {}}
    lock = threading.Lock()

    def one(path: Path) -> None:
        lesson, planted = json.loads((HERE / "lessons" / path.name).read_text()), json.loads(path.read_text())
        try:
            flagged = CHECKERS[checker](lesson, planted["content"], model)
        except llm.LLMError as exc:  # keep what is finished; run again to continue
            print(path.stem, "stopped:", exc, flush=True)
            return
        result = score(planted["content"], planted["edits"], flagged)
        with lock:
            done["lessons"][path.stem] = result
            out.write_text(json.dumps(done, indent=1, ensure_ascii=False))
            print(path.stem, sum(e["caught"] for e in result["edits"]), "of", len(result["edits"]), flush=True)

    todo = [p for p in sorted((HERE / "planted").glob("*.json")) if p.stem not in done["lessons"]]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, todo))
    done["lessons"] = dict(sorted(done["lessons"].items()))
    out.write_text(json.dumps(done, indent=1, ensure_ascii=False))
    report(done, name)


def report(done: dict, name: str) -> None:
    kinds, caught = Counter(), Counter()
    print(f"\n{name}: {done['checker']} with {done['model']}")
    for lesson, r in done["lessons"].items():
        c = sum(e["caught"] for e in r["edits"])
        print(f"  {lesson:26} caught {c:2} of {len(r['edits']):2}   other flags {r['other_flags']}")
        for e in r["edits"]:
            kinds[e["kind"]] += 1
            caught[e["kind"]] += e["caught"]
    print(f"  {'TOTAL':26} caught {sum(caught.values())} of {sum(kinds.values())}   " + ", ".join(f"{k} {caught[k]}/{kinds[k]}" for k in kinds))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    main(*sys.argv[1:4])
