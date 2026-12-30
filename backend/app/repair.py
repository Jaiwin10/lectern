"""Turns quiz results into lesson repairs and next-class starters.

Repairs use the same issue format as the reviewers, so Apply, Dismiss and
History work on them unchanged.
"""

from __future__ import annotations

import re
import time
from typing import Any

from . import checks, classes, db, jobs, llm, loop_db, loop_prompts, results
from .config import settings
from .pipeline import clean_markdown, content_hash, normalise_citations
from .quiz import QuizError, locate


def current_results(quiz: dict[str, Any], class_id: str | None = None) -> dict[str, Any]:
    """Results for one class, or for everyone when `class_id` is None."""
    return results.analyse(quiz, results.tally(quiz, *classes.answers(quiz, class_id)))


def lessons_of(quiz: dict[str, Any]) -> set[str]:
    return {m.get("lesson_id") or quiz["lesson_id"] for m in quiz["misconceptions"]}


def current_link(content: str, target: dict[str, Any], live: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """The linked passage as it stands now: the one taught, or one the teacher has since picked."""
    for excerpt in (target["excerpt"], live.get(target["misconception_id"], {}).get("excerpt")):
        heading, passage = locate(content, excerpt or "")
        if passage:
            return heading, passage
    return "", ""


def _evidence(f: dict[str, Any]) -> str:
    parts = [f"{q['choices']} of {q['answers']} chose it in {q['question_id']}" for q in f["questions"] if not q["excluded"]]
    return "; ".join(parts) + f". Overall {round(100 * f['rate'])}% of answers."


def _tidy(text: Any) -> str:
    text = normalise_citations(clean_markdown(str(text or "")))
    return re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", text, flags=re.M).strip()


def _verify(lesson: dict[str, Any], texts: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Fact-check every text. Anything the checker skips counts as unchecked, not as fine."""
    research = lesson["research"] or {}
    known = {s["id"] for kind in ("web", "books", "videos") for s in research.get(kind, [])}
    data = llm.complete_json(
        loop_prompts.CHECK_SYSTEM, loop_prompts.check_prompt(lesson, texts), model=settings.qc_model, temperature=0.1
    )
    said = {str(r.get("id")): r for r in data.get("results") or [] if isinstance(r, dict)}
    out = {}
    for key, text in texts.items():
        unknown = [i for i in checks.cited_ids(text) if i not in known]
        verdict = said.get(key, {}).get("verdict")
        if unknown:
            out[key] = {"ok": False, "note": f"It cites sources that don't exist: {', '.join(unknown)}."}
        elif verdict == "ok":
            out[key] = {"ok": True, "note": ""}
        elif verdict == "problem":
            out[key] = {"ok": False, "note": str(said[key].get("note") or "The fact check found a problem.")}
        else:
            out[key] = {"ok": False, "note": "The fact check didn't cover this text."}
    return out


def _fit_box(content: str, excerpt: str, fix: str) -> str:
    """A passage inside a "Common mistake" box keeps its label, and its replacement stays in the box."""
    span = checks.find_span(content, excerpt)
    if not fix or span is None or not content[content.rfind("\n", 0, span[0]) + 1: span[0]].startswith(">"):
        return fix
    fix = re.sub(r"^>[ ]?", "", fix, flags=re.M)
    fix = re.sub(r"^\*\*[^*\n]{3,40}[:：]\*\*\s*|^\*\*[^*\n]{3,40}\*\*\s*[:：]\s*", "", fix)
    return fix.replace("\n", "\n> ")


@jobs.handler("repair")
def run(lesson_id: str, quiz_id: str, class_id: str | None = None) -> dict[str, Any]:
    lesson, quiz = db.get_lesson(lesson_id), loop_db.get_quiz(quiz_id)
    if lesson is None or quiz is None or lesson_id not in lessons_of(quiz):
        raise QuizError("Quiz not found.")
    analysis = current_results(quiz, class_id)
    # A review quiz covers several lessons. Each lesson repairs only its own passages.
    flagged = [f for f in analysis["findings"] if f["flagged"] and f.get("lesson_id", lesson_id) == lesson_id]
    if not flagged:
        raise QuizError("No misunderstanding was common enough to need a repair.")
    live = {m["id"]: m for m in loop_db.list_misconceptions(lesson_id)}
    findings = []
    for i, f in enumerate(flagged, 1):
        heading, excerpt = current_link(lesson["content"], f, live)
        findings.append({**f, "label": f"M{i}", "heading": heading, "excerpt": excerpt, "evidence": _evidence(f)})

    data = llm.complete_json(loop_prompts.DESIGNER_SYSTEM, loop_prompts.repair_prompt(lesson, findings), temperature=0.3, quick=True)
    written = {str(r.get("id")): r for r in data.get("repairs") or [] if isinstance(r, dict)}
    texts = {}
    for f in findings:
        item = written.get(f["label"], {})
        fix, starter = _fit_box(lesson["content"], f["excerpt"], _tidy(item.get("repair"))) if f["excerpt"] else "", _tidy(item.get("starter"))
        if fix:
            texts[f"{f['label']}-repair"] = fix
        if starter:
            texts[f"{f['label']}-starter"] = starter
    if not texts:
        raise QuizError("The AI didn't return a usable repair. Try again.")
    verdicts = _verify(lesson, texts)

    issues, starters = [], []
    for i, f in enumerate(findings, 1):
        fix, starter = texts.get(f"{f['label']}-repair"), texts.get(f"{f['label']}-starter")
        why = str(written.get(f["label"], {}).get("why") or "")
        issues.append({
            "id": f"C{i}",
            "severity": "high" if f["rate"] >= 0.5 else "medium",
            "category": "classroom",
            "location": f["heading"],
            "excerpt": f["excerpt"],
            "problem": f"“{f['text']}”: {f['choices']} of {f['answers']} answers showed this idea.",
            "suggestion": why if fix else "No passage in the lesson is linked to this. Pick one, then ask for repairs again.",
            "fix": {"type": "replace" if fix else "none", "text": fix or ""},
            "status": "open",
            "misconception_id": f["misconception_id"],
            "check": verdicts.get(f"{f['label']}-repair"),
        })
        if starter:
            starters.append({
                "misconception_id": f["misconception_id"], "text": f["text"], "markdown": starter,
                "check": verdicts[f"{f['label']}-starter"],
            })
    db.update_lesson(lesson_id, qc_class={
        "summary": f"{len(flagged)} of {len(quiz['misconceptions'])} misunderstandings were still common after the lesson.",
        "score": None,
        "quiz_id": quiz_id,
        "class_id": class_id,
        "issues": issues,
        "starters": starters,
        "checks": [],
        "content_hash": content_hash(lesson["content"]),
        "ran_at": time.time(),
        "model": llm.name_for(settings.llm_model),
    })
    return {"repairs": sum(1 for i in issues if i["fix"]["text"]), "starters": len(starters)}
