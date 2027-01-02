"""The topic plan: what this subject needs, how the minutes are spent, and what must be backed by evidence."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from . import checks, documents, jobs, llm, locale_data, loop_db, openstax, plan_prompts, providers
from .config import settings
from .plan_prompts import FORMS, KINDS
from .quiz import SPARE, TARGETS, _norm, really_false
from .scripts import count_words
from .timing import ACTIVE_KINDS, bare

log = logging.getLogger("lectern.planner")

DOING = {"practice", "activity", "discussion"}


class PlanError(jobs.JobError):
    pass


# ---------------------------------------------------------------- minutes

def _share(values: list[float], total: int, least: int = 2) -> list[int]:
    """Whole minutes in proportion to `values` that add up to exactly `total`."""
    least = min(least, total // max(len(values), 1))
    spare = total - least * len(values)
    weight = sum(values) or 1
    exact = [v / weight * spare for v in values]
    out = [int(x) for x in exact]
    for i in sorted(range(len(values)), key=lambda i: out[i] - exact[i])[: spare - sum(out)]:
        out[i] += 1
    return [x + least for x in out]


def fit_minutes(sections: list[dict[str, Any]], minutes: int, reading_share: float) -> list[dict[str, Any]]:
    """Make the plan add up, and keep reading from crowding out the time students spend working."""
    active = [i for i, s in enumerate(sections) if s["kind"] in ACTIVE_KINDS]
    reading = [i for i in range(len(sections)) if i not in active]
    # An opening or a recap that runs long is reading for its own sake. Give that time to the ideas.
    wanted = [min(max(float(s["minutes"]), 1.0), {"hook": 3.0, "recap": 3.0, "refresher": 5.0}.get(s["kind"], 120.0)) for s in sections]
    total = sum(wanted)
    read = round(minutes * sum(wanted[i] for i in reading) / total) if active else minutes
    if active and reading:
        read = min(max(read, 2 * len(reading)), max(round(minutes * (reading_share + 0.05)), 2 * len(reading)), minutes - 2 * len(active))
    fitted = [0] * len(sections)
    for group, amount in ((reading, read), (active, minutes - read)):
        for i, m in zip(group, _share([wanted[i] for i in group], amount) if group else []):
            fitted[i] = m
    return [{**s, "minutes": m} for s, m in zip(sections, fitted)]


# ---------------------------------------------------------------- rules

def problems(plan: dict[str, Any], minutes: int) -> list[str]:
    found = []
    sections = [s for s in plan["sections"] if s["kind"] != "watch"]
    kinds = [s["kind"] for s in sections]
    if not 4 <= len(sections) <= 12:
        found.append("Use 4 to 12 sections.")
    if any(k not in KINDS for k in kinds):
        found.append("A section has an unknown kind.")
    if any(not s["title"].strip() or len(s["title"]) > 120 or "\n" in s["title"] for s in sections):
        found.append("Every section needs a title of up to 120 characters.")
    titles = [bare(s["title"]).casefold() for s in plan["sections"]]
    if len(set(titles)) != len(titles):
        found.append("Section titles must be different.")
    if "explain" not in kinds and "example" not in kinds:
        found.append("The plan needs at least one section that explains.")
    if not DOING & set(kinds):
        found.append("The plan needs an activity, practice or discussion.")
    if "check" not in kinds:
        found.append("The plan needs a check of understanding.")
    if any(s["minutes"] < 1 for s in sections):
        found.append("Every section needs at least 1 minute.")
    total = sum(s["minutes"] for s in sections)
    if total != minutes:
        found.append(f"The sections add up to {total} minutes, not {minutes}.")
    if not 1 <= len(plan["needs"]) <= 8:
        found.append("Use 1 to 8 evidence questions.")
    if any(not n["question"].strip() or not any(q.strip() for q in n["queries"]) for n in plan["needs"]):
        found.append("Every evidence question needs text and a search.")
    if not plan["forms"] or any(f not in FORMS for f in plan["forms"]):
        found.append("Choose content forms from the list.")
    return found


def _clean_needs(raw: Any) -> list[dict[str, Any]]:
    out = []
    for n in raw or []:
        if isinstance(n, dict) and str(n.get("question") or "").strip():
            queries = [" ".join(str(q).split())[:120] for q in n.get("queries") or [] if str(q).strip()][:2]
            question = " ".join(str(n["question"]).split())[:300]
            out.append({"id": f"N{len(out) + 1}", "question": question, "queries": queries or [question[:120]]})
    return out[:8]


# ---------------------------------------------------------------- making a plan

def make(lesson: dict[str, Any]) -> dict[str, Any]:
    prompt = plan_prompts.plan_prompt(lesson, documents.existing(lesson.get("document_ids") or []))
    wrong: list[str] = []
    for _ in range(2):
        extra = "\n\nYour last plan had these problems. Fix them:\n- " + "\n- ".join(wrong) if wrong else ""
        data = llm.complete_json(plan_prompts.PLANNER_SYSTEM, prompt + extra, model=settings.qc_model, temperature=0.4)
        plan = _read(data, lesson)
        wrong = problems(plan, lesson["minutes"])
        weak = (lesson.get("taught_before") or {}).get("weak")
        if weak and "refresher" not in [s["kind"] for s in plan["sections"]]:
            wrong.append("Add a refresher section for the ideas that are still weak.")
        if len(plan["needs"]) < 4:
            wrong.append(f"Give 4 to 7 evidence questions; you gave {len(plan['needs'])}.")
        if not lesson["objective"]:
            plan["aim"] = _aim(data, lesson)
            if not plan["aim"]:
                wrong.append("The plan needs an \"objective\": one full sentence that says what students will be able to do.")
        if not wrong:
            return plan
    raise PlanError("The AI couldn't make a workable plan. " + wrong[0] + " Try again, or make the " + ("objective" if lesson["objective"] else "topic") + " more specific.")


def _aim(data: dict[str, Any], lesson: dict[str, Any]) -> dict[str, str] | None:
    """The title and objective the AI chose for a topic the teacher only named. None if the objective is unusable."""
    def line(key: str, most: int) -> str:
        text = " ".join(bare(str(data.get(key) or "")).split())
        return text if len(text) <= most else ""

    objective = re.sub(r"^(?:the )?(?:students|learners) (?:will be able to|can) (\w)", lambda m: m.group(1).upper(), line("objective", 600), flags=re.I)
    # Only an audience the teacher typed counts, not one the AI assumed.
    who = line("audience", 200)
    if who.casefold() not in lesson["title"].casefold():
        who = ""
    if count_words(objective) < 4:
        return None
    return {
        "objective": objective, "title": line("title", 150) or lesson["title"],
        "audience": lesson["audience"] or who,
    }


def _read(data: dict[str, Any], lesson: dict[str, Any]) -> dict[str, Any]:
    sections = []
    for s in data.get("sections") or []:
        if not isinstance(s, dict):
            continue
        try:
            planned = float(s.get("minutes") or 0)
        except (TypeError, ValueError):
            planned = 0
        title = re.sub(r"^#+\s*", "", bare(" ".join(str(s.get("title") or "").split())))
        sections.append({"title": title, "kind": str(s.get("kind") or ""), "minutes": planned, "covers": str(s.get("covers") or "")[:400]})
    if sections:
        sections = fit_minutes(sections, lesson["minutes"], locale_data.level(lesson)["reading_share"])
    matters = data.get("country_matters") is True
    watch = " ".join(str(data.get("watch_title") or "Watch next").split())[:60]
    return {
        "subject": " ".join(str(data.get("subject") or "").split())[:80],
        "textbooks": [b for b in dict.fromkeys(str(t).split(" ")[0] for t in data.get("textbooks") or []) if b in openstax.BOOKS][: openstax.MOST_BOOKS],
        "topic_english": " ".join(str(data.get("topic_english") or lesson["title"]).split())[:100],
        "forms": list(dict.fromkeys(f for f in data.get("forms") or [] if f in FORMS))[:4] or ["worked_steps"],
        "picture_query": " ".join(str(data.get("picture_query") or "").split())[:80],
        "sections": [*sections, {"title": watch, "kind": "watch", "minutes": 0, "covers": ""}],
        "needs": _clean_needs(data.get("needs")),
        "country_note": str(data.get("country_note") or "")[:300] if matters else "",
        "ask_country": matters and not (lesson.get("country") or "").strip(),
        "studies": [], "accept_thin": False,
    }


def find_ideas(lesson: dict[str, Any], plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Fill the lesson's misunderstandings from published studies where possible. Returns the studies used."""
    kept = loop_db.list_misconceptions(lesson["id"])
    need = TARGETS - len(kept)
    if need <= 0:
        return []
    try:
        studies = [{**p, "id": f"E{i}"} for i, p in enumerate(providers.eric(plan["topic_english"]), 1)]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.warning("ERIC search failed: %s", exc)
        studies = []
    data = llm.complete_json(plan_prompts.PLANNER_SYSTEM, plan_prompts.ideas_prompt(lesson, plan, kept, studies, need + SPARE), model=settings.qc_model, temperature=0.3)
    by_id = {s["id"]: s for s in studies}
    seen, used = {_norm(m["text"]) for m in kept}, []
    offered = [i for i in data.get("ideas") or [] if isinstance(i, dict)]
    wrong = really_false(lesson, [str(i.get("text") or "") for i in offered])
    for idea in (i for i, bad in zip(offered, wrong) if bad):
        text = " ".join(str(idea.get("text") or "").split())
        if len(kept) >= TARGETS or not 5 <= len(text) <= 300 or _norm(text) in seen:
            continue
        seen.add(_norm(text))
        study, quote = by_id.get(str(idea.get("study") or "")), str(idea.get("quote") or "")
        # A study is credited only if the quoted words are really in it.
        real = study is not None and len(quote.split()) >= 5 and checks.find_span(study["text"], quote) is not None
        if real and study not in used:
            used.append(study)
        kept.append({"text": text, "origin": "source" if real else "ai", "source_id": study["id"] if real else None})
    loop_db.replace_misconceptions(lesson["id"], kept)
    return used


def edit(lesson: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Apply the teacher's changes. Their minutes are checked, never silently altered."""
    plan = dict(lesson["plan"])
    if changes.get("sections") is not None:
        watch = [s for s in plan["sections"] if s["kind"] == "watch"]
        plan["sections"] = [{**s, "title": bare(" ".join(s["title"].split()))} for s in changes["sections"] if s["kind"] != "watch"] + watch
    if changes.get("needs") is not None:
        plan["needs"] = _clean_needs(changes["needs"])
    if changes.get("forms") is not None:
        plan["forms"] = list(dict.fromkeys(changes["forms"]))
    wrong = problems(plan, lesson["minutes"])
    if wrong:
        raise PlanError(" ".join(wrong))
    return plan
