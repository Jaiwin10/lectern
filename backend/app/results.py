"""What didn't land. This is counting, not AI, so the same answers always give the same result."""

from __future__ import annotations

from typing import Any

from .quiz import KEYS

FLAG_RATE = 0.25
FLAG_CHOICES = 3
SMALL_GROUP = 10


def tally(quiz: dict[str, Any], responses: list[dict[str, Any]], totals: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    """Choices per question: settled answers from counted sheets, plus typed totals."""
    counts = {q["id"]: {**{k: 0 for k in KEYS}, "blank": 0} for q in quiz["questions"]}
    for r in responses:
        if r["status"] != "counted":
            continue
        for qid, answer in r["answers"].items():
            if qid in counts:
                counts[qid]["blank" if answer is None else answer] += 1
    for qid, typed in totals.items():
        for key, n in typed.items():
            if qid in counts and key in counts[qid]:
                counts[qid][key] += n
    return counts


def analyse(quiz: dict[str, Any], counts: dict[str, dict[str, int]]) -> dict[str, Any]:
    excluded = set(quiz["excluded"])
    findings = []
    for m in quiz["misconceptions"]:
        per_question, choices, answers = [], 0, 0
        for q in quiz["questions"]:
            linked = [o["key"] for o in q["options"] if o["misconception_id"] == m["id"]]
            if not linked:
                continue
            c = counts[q["id"]]
            picked, answered = sum(c[k] for k in linked), sum(c[k] for k in KEYS)
            per_question.append({
                "question_id": q["id"], "options": linked, "choices": picked, "answers": answered,
                "excluded": q["id"] in excluded,
            })
            if q["id"] not in excluded:
                choices += picked
                answers += answered
        rate = choices / answers if answers else None
        findings.append({
            "misconception_id": m["id"], "text": m["text"], "heading": m["heading"], "excerpt": m["excerpt"],
            **{k: m[k] for k in ("lesson_id", "lesson_title") if k in m},
            "questions": per_question, "choices": choices, "answers": answers,
            "rate": round(rate, 4) if rate is not None else None,
            "flagged": rate is not None and rate >= FLAG_RATE and choices >= FLAG_CHOICES,
        })
    findings.sort(key=lambda f: -(f["rate"] or 0))
    respondents = max((sum(c.values()) for c in counts.values()), default=0)
    return {
        "respondents": respondents, "small_group": respondents < SMALL_GROUP, "counts": counts, "findings": findings,
    }


def compare(first: dict[str, Any], second: dict[str, Any], repaired: set[str], same_group: bool) -> dict[str, Any]:
    """Put two analyses side by side. It reports a change and never claims a cause."""
    after = {f["misconception_id"]: f for f in second["findings"]}
    rows = []
    for f in first["findings"]:
        g = after.get(f["misconception_id"])
        both = g is not None and f["rate"] is not None and g["rate"] is not None
        rows.append({
            "misconception_id": f["misconception_id"], "text": f["text"], "repaired": f["misconception_id"] in repaired,
            "before": {k: f[k] for k in ("choices", "answers", "rate")},
            "after": {k: g[k] for k in ("choices", "answers", "rate")} if g else None,
            "change": round(g["rate"] - f["rate"], 4) if both else None,
        })
    notes = ["This shows what changed after the repair, not what caused it."]
    if not same_group:
        notes.append("A different group took the second quiz.")
    if first["small_group"] or second["small_group"]:
        notes.append(f"Fewer than {SMALL_GROUP} people took one of the quizzes, so this is too small to draw a conclusion.")
    return {"rows": rows, "notes": notes, "same_group": same_group}
