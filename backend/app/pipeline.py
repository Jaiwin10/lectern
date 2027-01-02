"""Runs the steps: plan -> research -> draft -> QC 1 (facts) + QC 2 (teaching) -> material, if asked for.

Each step saves its own output, so a failure only needs that step to be
retried. The two QC layers are independent: they use different prompts,
neither sees the other's report, and QC 2 never sees the sources.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from functools import partial
from typing import Any

from . import agent, checks, db, figures, jobs, llm, loop_db, planner, prompts, timing, verify
from .config import settings
from .locale_data import mistake_label
from .research import ResearchError
from .scripts import SENTENCE_END, terms
from .timing import bare

log = logging.getLogger("lectern.pipeline")

REVIEWS = ("qc_facts", "qc_teaching")
SEVERITIES = ("high", "medium", "low")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def is_busy(lesson_id: str) -> bool:
    return db.is_claimed(lesson_id)


def all_steps(lesson: dict[str, Any]) -> list[str]:
    return [*db.STEPS, *([db.MATERIAL] if db.MATERIAL in lesson["steps"] else [])]


def plan_for(lesson: dict[str, Any], step: str) -> list[str]:
    """Which steps to run when the instructor (re)starts `step`."""
    steps = _core_steps(lesson, step)
    if step != db.MATERIAL and lesson["steps"].get(db.MATERIAL, {}).get("status", "done") != "done":
        steps.append(db.MATERIAL)
    return steps


def _core_steps(lesson: dict[str, Any], step: str) -> list[str]:
    status = {k: v.get("status") for k, v in lesson["steps"].items()}
    # Lessons made before plans existed get one the next time they are researched or rewritten.
    first = [] if lesson.get("plan") else ["plan"]
    if step == "plan":
        return ["plan"] + [s for s in ("research", "draft", "qc_facts", "qc_teaching") if status.get(s) != "done"]
    if step == "research":
        return first + ["research"] + [s for s in ("draft", "qc_facts", "qc_teaching") if status.get(s) != "done"]
    if step == "draft":
        return first + ["draft", "qc_facts", "qc_teaching"]
    return [step]


def start(lesson_id: str, steps: list[str]) -> bool:
    def queue_steps() -> None:
        for s in steps:
            db.set_step(lesson_id, s, "pending")

    try:
        jobs.submit("pipeline", lesson_id, {"steps": steps}, before=queue_steps)
    except jobs.Busy:
        return False
    return True


def resume_waiting(now: float | None = None) -> int:
    """Continue lessons that stopped because the free allowance ran out, once it is back."""
    now = now or time.time()
    resumed = 0
    for row in db.list_lessons():
        waiting = [s for s in row["steps"].values() if s.get("status") == "failed" and s.get("retry_at")]
        if not waiting or min(s["retry_at"] for s in waiting) > now:
            continue
        steps = [s for s in all_steps(row) if row["steps"].get(s, {}).get("status") != "done"]
        if start(row["id"], steps):
            resumed += 1
    return resumed


def carry_on(lesson_ids: list[str]) -> int:
    """Continue lessons that a stopped server cut off, from the step they were at.

    One that keeps being cut off may be the reason, so after three times in a day it waits for the teacher.
    """
    started = 0
    for lesson_id in dict.fromkeys(lesson_ids):
        lesson = db.get_lesson(lesson_id)
        if lesson is None or jobs.cut_off(lesson_id) > 3:
            continue
        steps = [s for s in all_steps(lesson) if lesson["steps"].get(s, {}).get("status") in ("failed", "blocked")]
        started += bool(steps) and start(lesson_id, steps)
    return started


@jobs.handler("pipeline")
def _run(lesson_id: str, steps: list[str]) -> None:
    # The two reviews never see each other's work, so they run side by side.
    together = [s for s in steps if s in REVIEWS] if set(REVIEWS) <= set(steps) else []
    for step in steps:
        if step not in together:
            _run_step(lesson_id, step)
        elif step == together[0]:
            with ThreadPoolExecutor(max_workers=2) as pool:
                for done in [pool.submit(copy_context().run, _run_step, lesson_id, s) for s in together]:
                    done.result()


def _run_step(lesson_id: str, step: str) -> None:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        return
    blocked = _prerequisite_problem(lesson, step)
    if blocked:
        db.set_step(lesson_id, step, "blocked", blocked)
        return
    db.set_step(lesson_id, step, "running")
    try:
        {"plan": _plan, "research": _research, "draft": _draft, "qc_facts": _qc_facts, "qc_teaching": _qc_teaching, "material": _material}[step](lesson)
    except llm.AllowanceUsed as exc:
        db.set_step(lesson_id, step, "failed", f"{exc} Lectern will continue this lesson by itself then.", retry_at=exc.resets_at)
    except (llm.LLMError, ResearchError, jobs.JobError) as exc:
        db.set_step(lesson_id, step, "failed", str(exc))
    except Exception as exc:  # keep the server alive and tell the instructor
        log.exception("step %s failed for %s", step, lesson_id)
        db.set_step(lesson_id, step, "failed", f"Unexpected error: {exc.__class__.__name__}: {exc}")
    else:
        db.set_step(lesson_id, step, "done")


def _prerequisite_problem(lesson: dict[str, Any], step: str) -> str | None:
    if step == "research" and not lesson.get("plan"):
        return "Waiting for the plan."
    if step == "draft" and not (lesson.get("research") and lesson["steps"]["research"]["status"] == "done"):
        return "Waiting for research to finish."
    if step.startswith("qc") and not lesson["content"].strip():
        return "Waiting for a lesson draft."
    if step == "qc_facts" and not lesson.get("research"):
        return "Fact check needs the research sources."
    if step == db.MATERIAL and lesson["steps"]["qc_facts"]["status"] != "done":
        return "Waiting for the fact check, so no mistake is copied into the material."
    return None


# ---------------------------------------------------------------- steps

def _plan(lesson: dict[str, Any]) -> None:
    plan = planner.make(lesson)
    aim = plan.pop("aim", None)
    if aim:  # the teacher typed only a topic
        db.update_lesson(lesson["id"], **aim)
        lesson = {**lesson, **aim}
    plan["studies"] = planner.find_ideas(lesson, plan)
    db.update_lesson(lesson["id"], plan=plan)


def _material(lesson: dict[str, Any]) -> None:
    """Make the slides, worksheet and so on that the teacher asked for with the lesson.

    Only what is missing: a retry never repeats finished work or replaces a teacher's edits.
    """
    from . import derived

    have = {d["kind"] for d in derived.listing(lesson)}
    todo = [k for k in lesson["also"] or [] if k not in have]

    def make(kind: str) -> Exception | None:
        try:
            derived.make(lesson["id"], kind)
        except Exception as exc:
            if not isinstance(exc, (llm.LLMError, jobs.JobError)):
                log.exception("making %s failed for %s", kind, lesson["id"])
            return exc
        return None

    # Each thread keeps whose lesson this is.
    with ThreadPoolExecutor(max_workers=3) as pool:
        failed = {k: e for k, e in zip(todo, [f.result() for f in [pool.submit(copy_context().run, make, k) for k in todo]]) if e}
    out_of_allowance = next((e for e in failed.values() if isinstance(e, llm.AllowanceUsed)), None)
    if out_of_allowance:
        raise out_of_allowance
    if failed:
        raise jobs.JobError(f"Couldn't make: {', '.join(derived.NAMES[k] for k in failed)}. {next(iter(failed.values()))}")


def _research(lesson: dict[str, Any]) -> None:
    try:
        research = agent.run(lesson, lesson["plan"])
    except agent.ThinEvidence as exc:
        db.update_lesson(lesson["id"], research=exc.found)  # show what was found, even though it isn't enough
        raise
    _credit_studies(lesson, research)
    db.update_lesson(lesson["id"], research=research)


def _credit_studies(lesson: dict[str, Any], research: dict[str, Any]) -> None:
    """Give studies of student misunderstandings an ID in this lesson's sources, so their credit can be opened."""
    ids = {}
    for study in lesson["plan"].get("studies") or []:
        ids[study["id"]] = f"S{len(research['web']) + 1}"
        research["web"].append({
            "id": ids[study["id"]], "kind": "study", "title": study["title"], "url": study["url"], "domain": "eric.ed.gov",
            "tier": study["rating"]["tier"], "tier_label": study["rating"]["label"], "content": study["text"][:3000],
            "provider": "ERIC", "query": "student misunderstandings", "needs": [],
        })
    # Searching again renumbers the sources, so follow each credit by its address.
    old = {s["id"]: s["url"] for s in (lesson.get("research") or {}).get("web", [])}
    new = {s["url"]: s["id"] for s in research["web"]}
    known = loop_db.list_misconceptions(lesson["id"])
    for m in known:
        m["source_id"] = ids.get(m["source_id"]) or new.get(old.get(m["source_id"]))
    loop_db.replace_misconceptions(lesson["id"], known)


def clean_markdown(text: str) -> str:
    text = text.strip()
    fence = re.match(r"^```(?:markdown|md)?\s*\n(.*)\n```$", text, re.S)
    if fence:
        text = fence.group(1).strip()
    first_h1 = re.search(r"^#\s", text, re.M)
    if first_h1 and first_h1.start() > 0:
        text = text[first_h1.start():]
    # Give each line of the header block (objective, time, prerequisites) its own paragraph.
    first_h2 = text.find("\n## ")
    if first_h2 > 0:
        head = re.sub(r"\n(?=\*\*)", "\n\n", text[:first_h2])
        head = re.sub(r"\s*\[[SBV]\d+\]", "", head)  # the objective and what to know beforehand aren't facts from a source
        text = re.sub(r"\n{3,}", "\n\n", head) + text[first_h2:]
    return repair_diagrams(repair_tables(text))


_ARROW = re.compile(r"(\s*(?:<?-{2,}>|-{3,}|-\.+->?|={2,}>)(?:\s*\|[^|]*\|)?\s*)")


def repair_diagrams(text: str) -> str:
    """Flowcharts whose steps are only quoted labels ("Sun" --> "Moon") don't draw. Give each label a name."""
    def block(m: re.Match[str]) -> str:
        names: dict[str, str] = {}

        def step(part: str) -> str:
            label = re.fullmatch(r'"([^"]+)"', part)
            if not label:
                return part
            if part in names:
                return names[part]
            names[part] = f"step{len(names) + 1}"
            return f"{names[part]}[{part}]"

        lines = []
        for line in m[2].split("\n"):
            parts = _ARROW.split(line.strip())
            if len(parts) > 2 and any(p.startswith('"') for p in parts[::2]):
                line = "    " + "".join(p if i % 2 else step(p) for i, p in enumerate(parts))
            lines.append(line)
        return m[1] + "\n".join(lines)

    return re.sub(r"(```mermaid\s*\n\s*(?:graph|flowchart)\b[^\n]*\n)(.*?)(?=```)", block, text, flags=re.S)


def repair_tables(text: str) -> str:
    """Make each table's separator row match its header's column count, which models often get wrong."""
    lines = text.split("\n")
    for i in range(1, len(lines)):
        if re.fullmatch(r"\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*", lines[i]) and "|" in lines[i - 1]:
            cols = len([c for c in lines[i - 1].strip().strip("|").split("|")])
            lines[i] = "| " + " | ".join(["---"] * cols) + " |"
    return "\n".join(lines)


def normalise_citations(text: str) -> str:
    """[S1, S3] and [S1], [S3] -> [S1][S3], after one space, so every citation renders and checks the same way."""
    def split(m: re.Match[str]) -> str:
        return "".join(f"[{p}]" for p in re.split(r"\s*[,;]\s*", m.group(1)))

    text = re.sub(r"\[((?:[SBV]\d+)(?:\s*[,;]\s*[SBV]\d+)+)\]", split, text)
    text = re.sub(r"(\[[SBV]\d+\])(?:\s*[,;]\s*(?=\[[SBV]\d+\]))", r"\1", text)  # "[S1], [S3]" as well
    return re.sub(r"(?<=[^\s\[\](])(?=\[[SBV]\d+\])", " ", text)


def cite_once(line: str) -> str:
    """Within a paragraph, keep a repeated citation only where it last appears. A tag on every sentence is hard to read."""
    parts = re.split(r"((?:\s*\[[SBV]\d+\])+)", line)
    for i in range(1, len(parts) - 2, 2):
        if parts[i].split() == parts[i + 2].split():
            parts[i] = ""
    return "".join(parts)


def match_headings(text: str, plan: dict[str, Any]) -> str:
    """Restore the plan's headings where the model reworded, renumbered or annotated them."""
    sections = plan["sections"]
    lines = list(re.finditer(r"^##\s+(?!#)(.+?)\s*$", text, re.M))
    wanted = [s for s in sections if s["kind"] != "watch"]
    has_watch = len(lines) == len(wanted) + 1
    if len(lines) != len(wanted) and not has_watch:
        return text  # a section is missing or extra; the checks below decide
    for m, s in reversed(list(zip(lines, sections))):
        heading = f"## {s['title']}" + (f" ({s['minutes']} min)" if s["kind"] != "watch" else "")
        text = text[: m.start()] + heading + text[m.end():]
    return text


def place_pictures(text: str, images: list[dict[str, Any]]) -> str:
    """Turn ![caption](P1) into the real picture with its credit. Remove any other picture."""
    known = {p["id"]: p for p in images}

    def swap(m: re.Match[str]) -> str:
        p = known.get(m.group(2).strip())
        if not p:
            return ""
        caption = m.group(1).replace("[", "(").replace("]", ")") or p["title"]
        author = re.sub(r"[\[\]<>]", "", p["author"])
        return f"![{caption}]({p['image']})\n\n*{caption}. Picture: {author}, {p['licence']}, [Wikimedia Commons]({p['url']}).*"

    return re.sub(r"!\[([^\]]*)\]\(([^)]*)\)", swap, text)


def mark_mistakes(text: str, lesson: dict[str, Any], ideas: list[str]) -> str:
    """Put a label on any wrong idea the writer stated like a fact. A student who skims must never learn the mistake."""
    label = mistake_label(lesson)
    kinds = {bare(s["title"]).casefold(): s["kind"] for s in lesson["plan"]["sections"]}
    wanted = [set(terms(i)) for i in ideas]
    out, kind, code = [], "", False
    for block in re.split(r"(\n\s*\n|^#{1,6} [^\n]*\n?)", text, flags=re.M):
        heading = None if code else re.match(r"##\s+(?!#)(.+)", block)
        if heading:
            kind = kinds.get(bare(heading.group(1)).casefold(), "")
        inside, code = code, code ^ (block.count("```") % 2 == 1)
        # Tasks and quizzes may ask students to judge a wrong idea, so those stay as written.
        if inside or code or "```" in block or kind in ("practice", "activity", "discussion", "check") or re.match(r"\s*(?:[#>|]|[-*+]\s|\d+[.)]\s|$)", block):
            out.append(block)
            continue
        sentences = re.split(SENTENCE_END, block.strip())
        for n, sentence in enumerate(sentences):
            said = terms(re.sub(r"\[[SBV]\d+\]", "", sentence))
            if any(len(i & set(said)) >= 0.8 * len(i) and len(said) <= 1.3 * len(i) + 2 for i in wanted if len(i) > 3):
                idea = re.sub(r"\s*\[[SBV]\d+\]", "", sentence).strip(" \"“”«»*")
                before, after = " ".join(sentences[:n]), " ".join(sentences[n + 1:])
                block = (before + "\n\n" if before else "") + f"> **{label}:** “{idea}” {after}".rstrip() + block[len(block.rstrip()):]
                break
        out.append(block)
    return "".join(out)


def link_mistakes(lesson: dict[str, Any], text: str) -> None:
    """Tie each wrong idea to the passage that corrects it, so a repair after the quiz knows what to rewrite."""
    label = re.escape(mistake_label(lesson))
    boxes = [m.group(1).strip() for m in re.finditer(rf"^>\s*\*\*{label}\s*[:：]?\*\*\s*[:：]?\s*(.+)$", text, re.M)]
    ideas = loop_db.list_misconceptions(lesson["id"])
    free = list(boxes)
    for idea in ideas:
        words = set(terms(idea["text"]))
        # The idea is quoted first, so the start of the box says which one it is.
        fit = {b: len(words & set(terms(b[: 2 * len(idea["text"]) + 40]))) / max(len(words), 1) for b in free}
        best = max(fit, key=lambda b: fit[b], default=None)
        if best is None or fit[best] < 0.6:
            continue
        free.remove(best)
        before = re.findall(r"^##\s+(?!#)(.+?)\s*$", text[: text.find(best)], re.M)
        idea.update(excerpt=best, heading=before[-1] if before else "")
    if boxes:
        loop_db.replace_misconceptions(lesson["id"], ideas)


def _correction_note(changed: list[dict[str, Any]]) -> str:
    citations = sum(1 for c in changed if c.get("wrong_citations"))
    parts = [f"{len(changed) - citations} statement(s)"] * (len(changed) > citations) + [f"{citations} citation(s)"] * bool(citations)
    return f"AI corrected {' and '.join(parts)} after checking every claim"


def _draft(lesson: dict[str, Any]) -> None:
    plan, research = lesson["plan"], lesson["research"]
    ideas = loop_db.list_misconceptions(lesson["id"])
    text = llm.complete(prompts.WRITER_SYSTEM, prompts.writer_prompt(lesson, plan, ideas), temperature=0.4)
    text = match_headings(normalise_citations(clean_markdown(text)), plan)
    needed = sum(1 for s in plan["sections"] if s["kind"] != "watch")
    if len(text) < 1200 or text.count("\n## ") < needed:
        raise llm.LLMError("The draft came back incomplete (too short or missing sections). Retry this step.")

    # Models often write short. Expand only the thin sections, once.
    measured = timing.of(lesson, text)
    if prompts.thin_sections(measured):
        text = expand_sections(lesson, text, measured)
    text = mark_mistakes(place_pictures(text, research.get("images") or []), lesson, [m["text"] for m in ideas])
    note = "AI draft" if not lesson["content"] else "AI draft (regenerated; earlier text kept in history)"
    db.save_content(lesson["id"], text, note, "ai")

    # Correct unsound claims before the teacher sees them. The first draft stays in history.
    try:
        corrected, changed = verify.correct(lesson, text)
    except llm.LLMError as exc:
        log.warning("correction pass failed, keeping the draft for review: %s", exc)
        changed = []
    # Every sentence kept its own citation until it was checked against it.
    tidy = "\n".join(line if line.startswith("|") else cite_once(line) for line in (corrected if changed else text).split("\n"))
    if tidy != text:
        db.save_content(lesson["id"], tidy, _correction_note(changed) if changed else "Repeated citations joined", "ai")
    # Figures come last, so they are made from text that has already been checked.
    text = figures.design(lesson, tidy)
    if text != tidy:
        db.save_content(lesson["id"], text, "Figures added", "ai")
    link_mistakes(lesson, text)
    # Older reviews no longer describe this text.
    db.update_lesson(lesson["id"], qc_facts=None, qc_teaching=None, qc_class=None)


def section_bodies(text: str) -> dict[str, tuple[str, str]]:
    """Map the cleaned heading (as timing reports it) to (heading line, body)."""
    out = {}
    matches = list(re.finditer(r"^##\s+(?!#)(.+?)\s*$", text, re.M))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        clean = bare(m.group(1))
        out[clean] = (m.group(0).lstrip("# ").strip(), text[m.end():end])
    return out


def expand_sections(lesson: dict[str, Any], text: str, measured: dict[str, Any]) -> str:
    """Rewrite each thin section on its own. Models follow a length for one section far better than for several."""
    bodies = section_bodies(text)

    def rewrite(section: dict[str, Any]) -> tuple[str, str] | None:
        clean = section["heading"]
        line, old = bodies[clean]
        try:
            answer = llm.complete(prompts.WRITER_SYSTEM, prompts.expand_prompt(lesson, section, line, old, measured), temperature=0.4)
        except llm.LLMError as exc:
            log.warning("could not expand %r, keeping it: %s", clean, exc)
            return None
        found = section_bodies("\n" + repair_tables(normalise_citations(answer.strip())))
        body = (found.get(clean) or next(iter(found.values()), ("", "")))[1].strip()
        # Keep the original if the rewrite is no longer, or runs far past its time.
        if len(found) > 1 or not len(old.strip()) < len(body) or timing.estimate(f"## x\n{body}", wpm=measured["wpm"])["estimated_total"] > section["planned"] * 1.4 + 1:
            return None
        return clean, body

    with ThreadPoolExecutor(max_workers=3) as pool:
        done = [r for r in pool.map(rewrite, prompts.thin_sections(measured)) if r]
    for clean, body in done:
        line, old = bodies[clean]
        text = text.replace(f"## {line}{old}", f"## {line}\n{body}\n\n", 1)
    return text


def _normalise_issues(raw: list[Any], prefix: str) -> list[dict[str, Any]]:
    issues = []
    for i, item in enumerate(raw or [], 1):
        if not isinstance(item, dict):
            continue
        fix: dict[str, Any] = item["fix"] if isinstance(item.get("fix"), dict) else {}
        fix_type = str(fix.get("type"))
        fix_type = fix_type if fix_type in ("replace", "insert_after") else "none"
        issues.append({
            "id": f"{prefix}{i}",
            "severity": item.get("severity") if item.get("severity") in SEVERITIES else "medium",
            "category": str(item.get("category") or "general"),
            "location": str(item.get("location") or ""),
            "excerpt": str(item.get("excerpt") or ""),
            "problem": str(item.get("problem") or ""),
            "suggestion": str(item.get("suggestion") or ""),
            "fix": {"type": fix_type, "text": str(fix.get("text") or "") if fix_type != "none" else ""},
            "status": "open",
        })
    issues.sort(key=lambda x: SEVERITIES.index(x["severity"]))
    return issues


def _qc_facts(lesson: dict[str, Any]) -> None:
    content = lesson["content"]
    with ThreadPoolExecutor(max_workers=1) as pool:
        overall = pool.submit(copy_context().run, partial(
            llm.complete_json, prompts.FACTS_SYSTEM, prompts.overall_prompt(lesson), model=settings.qc_model, temperature=0.1))
        claims = verify.claims(lesson, content)
        data = overall.result()
    if not claims:
        raise llm.LLMError("The fact check returned no claims. Retry this step.")
    counts = {v: sum(1 for c in claims if c["verdict"] == v) for v in ("supported", "well_established", "unsupported", "misleading", "incorrect")}
    report = {
        "summary": str(data.get("summary", "")),
        "score": round(100 * (counts["supported"] + counts["well_established"]) / len(claims)),
        "counts": counts,
        "claims": claims,
        "source_review": [s for s in data.get("source_review", []) if isinstance(s, dict)],
        "gaps": [str(g) for g in data.get("gaps", [])],
        "issues": _normalise_issues(verify.issues(claims, content), "F"),
        "checks": checks.fact_checks(content, lesson["research"] or {}),
        "content_hash": content_hash(content),
        "ran_at": time.time(),
        "model": llm.name_for(settings.qc_model),
    }
    db.update_lesson(lesson["id"], qc_facts=report)


def _qc_teaching(lesson: dict[str, Any]) -> None:
    measured = timing.of(lesson)
    data = llm.complete_json(
        prompts.TEACHING_SYSTEM, prompts.teaching_prompt(lesson, measured), model=settings.qc_model, temperature=0.2
    )
    rubric = []
    for r in data.get("rubric", []):
        if isinstance(r, dict):
            try:
                score = max(1, min(5, int(round(float(r.get("score", 0))))))
            except (TypeError, ValueError):
                continue
            rubric.append({"dimension": str(r.get("dimension", "")), "score": score, "reason": str(r.get("reason", ""))})
    coverage = [
        {
            "component": str(c.get("component", "")),
            "coverage": c.get("coverage") if c.get("coverage") in ("full", "partial", "missing") else "partial",
            "where": str(c.get("where") or ""),
            "practiced": bool(c.get("practiced")),
            "note": str(c.get("note") or ""),
        }
        for c in data.get("coverage", []) if isinstance(c, dict)
    ]
    report = {
        "summary": str(data.get("summary", "")),
        "score": round(sum(r["score"] for r in rubric) / len(rubric), 1) if rubric else None,
        "coverage": coverage,
        "rubric": rubric,
        "strengths": [str(s) for s in data.get("strengths", [])],
        "issues": _normalise_issues(data.get("issues", []), "T"),
        "checks": checks.teaching_checks(lesson),
        "content_hash": content_hash(lesson["content"]),
        "ran_at": time.time(),
        "model": llm.name_for(settings.qc_model),
    }
    db.update_lesson(lesson["id"], qc_teaching=report)


# ---------------------------------------------------------------- applying QC recommendations

class FixError(RuntimeError):
    pass


def _find_issue(lesson: dict[str, Any], layer: str, issue_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    report = lesson.get(layer)
    if not report:
        raise FixError("This review has not been run yet.")
    for issue in report["issues"]:
        if issue["id"] == issue_id:
            return report, issue
    raise FixError("That recommendation no longer exists. The review may have been re-run.")


def set_issue_status(lesson_id: str, layer: str, issue_id: str, status: str) -> None:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise FixError("Lesson not found.")
    report, issue = _find_issue(lesson, layer, issue_id)
    issue["status"] = status
    db.update_lesson(lesson_id, **{layer: report})


def apply_issue(lesson_id: str, layer: str, issue_id: str, use_ai: bool) -> None:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise FixError("Lesson not found.")
    report, issue = _find_issue(lesson, layer, issue_id)
    content = lesson["content"]
    if (issue.get("check") or {}).get("ok") is False:
        raise FixError(f"This repair didn't pass its fact check: {issue['check']['note']} Edit the passage by hand instead.")
    if use_ai:
        revised = llm.complete(prompts.REVISE_SYSTEM, prompts.revise_prompt(figures.hide(content), issue), temperature=0.2)
        revised = figures.show(normalise_citations(clean_markdown(revised)), content, keep=True)
        if len(revised) < len(content) * 0.6:
            raise FixError("The AI revision came back much shorter than the lesson, so it was not applied.")
        how = "with AI"
    else:
        revised = checks.apply_fix(content, issue)
        if revised is None:
            raise FixError(
                "The quoted passage is no longer in the lesson (it may have been edited), "
                "or this recommendation has no direct fix. Try 'Apply with AI' or edit by hand."
            )
        how = "directly"
    label = {"qc_facts": "Fact check", "qc_teaching": "Teaching review"}.get(layer, "Classroom repair")
    version_id = db.save_content(lesson_id, revised, f"{label} {issue_id} applied {how}: {issue['problem'][:80]}", "qc")
    issue["status"] = "applied"
    if layer == "qc_class" and loop_db.get_quiz(report["quiz_id"]):
        loop_db.add_repair(report["quiz_id"], issue["misconception_id"], version_id)
    db.update_lesson(lesson_id, **{layer: report})
