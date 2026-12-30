"""Exit quizzes. The AI writes them; the rules here decide whether they are usable."""

from __future__ import annotations

import random
import re
import time
from collections import Counter
from typing import Any

from . import checks, db, jobs, llm, loop_db, loop_prompts
from .config import settings
from .scripts import terms
from .timing import bare, split_sections

TARGETS = 3
SPARE = 2  # extra ideas to ask for, because some turn out to be true
QUESTIONS = 5
ATTEMPTS = 3
MOST_ATTEMPTS = 5
KEYS = ("A", "B", "C", "D")
_WORKING = re.compile(r"\(M\d\)|\b(?:believe|idea|misconception)\s+M\d\b", re.I)  # the prompt's own labels
_POSITIONAL = re.compile(r"\b(all|none|both|neither|any) of (the )?(above|these|them)\b|\b(both|neither) [A-D] (and|nor|or) [A-D]\b", re.I)


class QuizError(jobs.JobError):
    pass


# ---------------------------------------------------------------- rules

def _norm(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def tested_in(questions: list[dict[str, Any]]) -> Counter:
    """How many questions test each misunderstanding."""
    return Counter(
        mid for q in questions for mid in {o["misconception_id"] for o in q["options"] if o["misconception_id"]}
    )


def problems(
    questions: list[dict[str, Any]], misconceptions: list[dict[str, Any]], parent: list[dict[str, Any]] | None = None,
    seen: list[dict[str, Any]] | None = None,
) -> list[str]:
    found = []
    known = {m["id"]: m["text"] for m in misconceptions}
    if len(known) != TARGETS:
        found.append(f"A quiz needs {TARGETS} misunderstandings; this lesson has {len(known)}.")
    if len(questions) != QUESTIONS:
        found.append(f"A quiz needs {QUESTIONS} questions; this one has {len(questions)}.")
    if len({_norm(q["text"]) for q in questions}) != len(questions):
        found.append("Two questions are the same.")
    for i, q in enumerate(questions, 1):
        options = q["options"]
        if not q["text"].strip():
            found.append(f"Question {i} has no text.")
        if tuple(o["key"] for o in options) != KEYS:
            found.append(f"Question {i} needs four options, A to D.")
        if any(not o["text"].strip() for o in options):
            found.append(f"Question {i} has an empty option.")
        # Compare the raw text: "x + 1" and "x - 1" differ only in punctuation.
        elif len({" ".join(o["text"].split()) for o in options}) != len(options):
            found.append(f"Question {i} has two identical options.")
        if sum(o["correct"] for o in options) != 1:
            found.append(f"Question {i} needs exactly one correct option.")
        if any(o["correct"] and o["misconception_id"] for o in options):
            found.append(f"Question {i} links its correct option to a misunderstanding.")
        if any(o["misconception_id"] and o["misconception_id"] not in known for o in options):
            found.append(f"Question {i} links to a misunderstanding this lesson doesn't have.")
        if any(_WORKING.search(t) for t in (q["text"], *(o["text"] for o in options))):
            found.append(f"Question {i} shows an ID such as M1 to students. Write only the answer itself.")
        if any(_POSITIONAL.search(o["text"]) for o in options):
            found.append(f"Question {i} has an option that refers to other options.")
    counts = tested_in(questions)
    if parent is None:
        for mid, text in known.items():
            if counts[mid] < 2:
                found.append(f"“{text}” is tested by {counts[mid]} question(s); it needs at least 2.")
    else:
        before = tested_in(parent)
        for mid, text in known.items():
            if counts[mid] != before[mid]:
                found.append(f"“{text}” is tested by {counts[mid]} question(s); the first quiz used {before[mid]}.")
    old = {_norm(q["text"]) for q in [*(parent or []), *(seen or [])]}
    if any(_norm(q["text"]) in old for q in questions):
        found.append("A question repeats one from an earlier quiz.")
    return found


def shuffle(questions: list[dict[str, Any]], seed: str) -> list[dict[str, Any]]:
    """Models favour certain positions for the right answer, so place options at random."""
    rng = random.Random(seed)
    out = []
    for q in questions:
        options = [dict(o) for o in q["options"]]
        rng.shuffle(options)
        for key, option in zip(KEYS, options):
            option["key"] = key
        out.append({**q, "options": options})
    return out


# ---------------------------------------------------------------- misunderstandings

def locate(content: str, excerpt: str) -> tuple[str, str]:
    """Return (heading, exact passage) for an excerpt, or two empty strings if it isn't in the lesson."""
    span = checks.find_span(content, excerpt)
    if span is None:
        return "", ""
    headings = re.findall(r"^##\s+(?!#)(.+?)\s*$", content[: span[0]], re.M)
    return (headings[-1] if headings else "Introduction"), content[span[0]:span[1]]


def save_misconceptions(lesson: dict[str, Any], items: list[dict[str, Any]]) -> None:
    """Store the teacher's list. Wording they changed becomes theirs."""
    if len(items) > TARGETS:
        raise QuizError(f"Choose up to {TARGETS} misunderstandings.")
    texts = [" ".join(i["text"].split()) for i in items]
    if any(len(t) < 5 or len(t) > 300 for t in texts):
        raise QuizError("Write each misunderstanding in 5 to 300 characters.")
    if len({_norm(t) or t for t in texts}) != len(texts):
        raise QuizError("Two misunderstandings are the same.")
    current = {m["id"]: m for m in loop_db.list_misconceptions(lesson["id"])}
    rows, used = [], set()
    for text, item in zip(texts, items):
        old = current.get(item.get("id") or "")
        if old and old["id"] in used:
            old = None
        excerpt = item.get("excerpt")
        if excerpt is None:  # not sent: keep the link it had
            heading, passage = (old["heading"], old["excerpt"]) if old else ("", "")
        else:
            heading, passage = locate(lesson["content"], excerpt)
            if excerpt.strip() and not passage:
                raise QuizError("That passage isn't in the saved lesson. Copy it exactly as it appears.")
        same = old is not None and old["text"] == text
        if old:
            used.add(old["id"])
        rows.append({
            # New wording is a new idea, so it must not inherit older results.
            "id": old["id"] if same else None, "text": text,
            "origin": old["origin"] if same else "teacher", "source_id": old["source_id"] if same else None,
            "heading": heading, "excerpt": passage,
        })
    loop_db.replace_misconceptions(lesson["id"], rows)


def really_false(lesson: dict[str, Any], texts: list[str]) -> list[bool]:
    """Whether each supposed wrong idea is wrong. A true one would have the lesson "correct" something right."""
    if not texts:
        return []
    try:
        data = llm.complete_json(
            loop_prompts.CHECK_SYSTEM, loop_prompts.false_prompt(lesson, texts), model=settings.qc_model, temperature=0.1,
            reason=True, list_key="statements",
        )
    except llm.LLMError:
        return [True] * len(texts)  # the teacher still sees and edits the list
    said = {str(s.get("id")): s.get("verdict") for s in data.get("statements") or [] if isinstance(s, dict)}
    return [said.get(str(i), "false") == "false" for i in range(1, len(texts) + 1)]


@jobs.handler("misconceptions")
def suggest_misconceptions(lesson_id: str) -> dict[str, Any]:
    """Keep what the teacher listed, fill up to three, and link each to a passage."""
    lesson = _lesson_with_text(lesson_id)
    kept = loop_db.list_misconceptions(lesson_id)
    need = TARGETS - len(kept)
    if need <= 0 and all(m["excerpt"] for m in kept):
        return {"added": 0}
    data = llm.complete_json(
        loop_prompts.DESIGNER_SYSTEM, loop_prompts.misconceptions_prompt(lesson, kept, need + SPARE if need > 0 else 0), temperature=0.3
    )
    links = {str(x.get("id")): x for x in data.get("links") or [] if isinstance(x, dict)}
    for m in kept:
        if not m["excerpt"] and m["id"] in links:
            m["heading"], m["excerpt"] = locate(lesson["content"], str(links[m["id"]].get("excerpt") or ""))
    seen = {_norm(m["text"]) for m in kept}
    sources = {s["id"]: s.get("content") or "" for s in (lesson["research"] or {}).get("web", [])}
    added = 0
    offered = [i for i in data.get("misconceptions") or [] if isinstance(i, dict)] if need > 0 else []
    wrong = really_false(lesson, [str(i.get("text") or "") for i in offered])
    for item in (i for i, bad in zip(offered, wrong) if bad):
        if added >= need:
            break
        text = " ".join(str(item.get("text") or "").split())
        if len(text) < 5 or _norm(text) in seen:
            continue
        seen.add(_norm(text))
        heading, excerpt = locate(lesson["content"], str(item.get("excerpt") or ""))
        source_id, quote = str(item.get("source_id") or ""), str(item.get("source_quote") or "")
        # "Found in a source" is only claimed when the quoted words really are in it.
        real = len(quote) >= 20 and checks.find_span(sources.get(source_id, ""), quote) is not None
        kept.append({
            "text": text, "origin": "source" if real else "ai", "source_id": source_id if real else None,
            "heading": heading, "excerpt": excerpt,
        })
        added += 1
    if added < need:
        raise QuizError("The AI didn't return enough usable misunderstandings. Try again, or write your own.")
    loop_db.replace_misconceptions(lesson_id, kept)
    return {"added": added}


# ---------------------------------------------------------------- writing quizzes

def _lesson_with_text(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise QuizError("Lesson not found.")
    if not lesson["content"].strip():
        raise QuizError("Write the lesson first.")
    return lesson


def _parse(data: dict[str, Any], labels: dict[str, dict]) -> list[dict[str, Any]]:
    questions = []
    for i, q in enumerate(data.get("questions") or [], 1):
        if not isinstance(q, dict):
            continue
        options = []
        for key, o in zip("ABCDEFGH", q.get("options") or []):
            o = o if isinstance(o, dict) else {}
            label = str(o.get("misconception") or "").strip()
            options.append({
                "key": key, "text": " ".join(str(o.get("text") or "").split()), "correct": o.get("correct") is True,
                # An unknown label is kept, so the rules report it rather than hide it.
                "misconception_id": labels[label]["id"] if label in labels else (label or None),
            })
        questions.append({
            "id": f"Q{i}", "text": str(q.get("text") or "").strip(), "options": options,
            "explanation": str(q.get("explanation") or "").strip(),
        })
    return questions


def review(lesson: dict[str, Any], questions: list[dict[str, Any]], labels: dict[str, dict]) -> tuple[list[dict[str, str]], dict[str, list[str]]]:
    """A second model call answers the quiz without the key or the links. Disagreement means they may be wrong.

    Returns the warnings about the key, and the options whose link it didn't find for itself.
    """
    try:
        data = llm.complete_json(
            loop_prompts.CHECK_SYSTEM, loop_prompts.review_prompt(lesson, questions, labels),
            model=settings.qc_model, temperature=0.1, reason=True, list_key="questions",
        )
    except llm.LLMError:
        data = {}
    said = {str(r.get("id")): r for r in data.get("questions") or [] if isinstance(r, dict)}
    names = {m["id"]: label for label, m in labels.items()}
    warnings, doubted = [], {}
    for q in questions:
        r = said.get(q["id"])
        if r is None or not isinstance(r.get("right"), list):
            warnings.append({"question_id": q["id"], "note": "The answer key couldn't be checked. Check it yourself."})
            continue
        right = sorted({str(k).strip().upper() for k in r["right"]} & set(KEYS))
        key = next(o["key"] for o in q["options"] if o["correct"])
        detail = " ".join(str(r.get("note") or "").split())
        if right != [key]:
            found = "no option to be fully correct" if not right else "the answer to be " + " or ".join(right)
            warnings.append({"question_id": q["id"], "note": f"The key says {key}, but a second check found {found}. {detail}".strip()})
        shows = r.get("shows")
        if isinstance(shows, dict):
            said_of = {str(k).strip().upper(): str(v or "").strip().upper() for k, v in shows.items()}
            weak = [o["key"] for o in q["options"] if o["misconception_id"] and said_of.get(o["key"], "") != names[o["misconception_id"]]]
            if weak:
                doubted[q["id"]] = weak
    return warnings, doubted


def drop_links(questions: list[dict[str, Any]], doubted: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Treat doubtful options as ordinary mistakes, so nobody is counted as holding an idea they didn't show."""
    return [
        {**q, "options": [{**o, "misconception_id": None} if o["key"] in doubted.get(q["id"], ()) else o for o in q["options"]]} for q in questions
    ]


@jobs.handler("quiz")
def generate(lesson_id: str, parent_id: str | None = None) -> dict[str, Any]:
    lesson = _lesson_with_text(lesson_id)
    parent = None
    if parent_id:
        parent = loop_db.get_quiz(parent_id)
        if parent is None or parent["lesson_id"] != lesson_id or parent["parent_id"] or parent["kind"] != "lesson" or not parent["frozen_at"]:
            raise QuizError("Use the first quiz with your class before making a second one.")
        targets = parent["misconceptions"]
    else:
        targets = [{k: m[k] for k in ("id", "text", "heading", "excerpt")} for m in loop_db.list_misconceptions(lesson_id)]
    if len(targets) != TARGETS:
        raise QuizError(f"Choose {TARGETS} misunderstandings first.")
    before = parent["questions"] if parent else None
    counts = tested_in(before) if before else None
    # A third quiz mustn't repeat the second one either.
    siblings = [q for z in loop_db.list_quizzes(lesson_id) if parent and z["parent_id"] == parent["id"] for q in z["questions"]]
    questions, warnings = _write(lesson, targets, counts, before, siblings)
    return {"quiz_id": loop_db.create_quiz(lesson_id, questions, targets, parent_id, warnings), "warnings": len(warnings)}


def _around(content: str, targets: list[dict[str, Any]]) -> str:
    """The sections that deal with these ideas. Whole lessons would bury them, and three of them cost a lot of free allowance."""
    sections = split_sections(content)
    wanted: set[int] = set()
    for t in targets:
        found = [i for i, (heading, body) in enumerate(sections) if t["excerpt"] and t["excerpt"] in body]
        found = found or [i for i, (heading, _) in enumerate(sections) if t["heading"] and bare(heading) == bare(t["heading"])]
        if not found:
            # No passage is linked: take the section that shares the most words with the idea.
            words = set(terms(t["text"]))
            best = max(range(len(sections)), key=lambda i: len(words & set(terms(sections[i][0] + " " + sections[i][1]))), default=None)
            found = [] if best is None else [best]
        wanted.update(found[:1])
    return "\n\n".join(f"## {sections[i][0]}\n{sections[i][1].strip()}" for i in sorted(wanted)) or content


@jobs.handler("review_quiz")
def generate_review(lesson_id: str, class_id: str | None = None) -> dict[str, Any]:
    """One quiz that checks the three most overdue misunderstandings again, across lessons."""
    from . import memory

    picked = memory.timeline(class_id)  # overdue ones first, then the next to come
    if len(picked) < TARGETS:
        raise QuizError(f"A review needs {TARGETS} misunderstandings that this class has been tested on. There are {len(picked)} so far.")
    picked = picked[:TARGETS]
    targets = [
        {"id": e["misconception_id"], **{k: e[k] for k in ("text", "heading", "excerpt", "lesson_id", "lesson_title")}} for e in picked
    ]
    wanted = {t["id"] for t in targets}
    parts, web, seen = [], [], []
    for source in dict.fromkeys(t["lesson_id"] for t in targets):
        other = db.get_lesson(source)
        if other is None:
            continue
        parts.append(f"# {other['title']}\n{_around(other['content'], [t for t in targets if t['lesson_id'] == source])}")
        web += (other["research"] or {}).get("web", [])[:4]
        seen += [q for z in loop_db.list_quizzes(source) for q in z["questions"] if wanted & {o["misconception_id"] for o in q["options"]}]
    home = _lesson_with_text(lesson_id)
    # Source IDs repeat between lessons, so the citations are dropped and the sources renumbered.
    mixed = {
        **home, "title": "Review: " + ", ".join(dict.fromkeys(t["lesson_title"] for t in targets)),
        "objective": "Check whether earlier misunderstandings have stayed away.",
        "content": re.sub(r"\s*\[[SBV]\d+\]", "", "\n\n".join(parts)),
        "research": {"web": [{**s, "id": f"S{i}"} for i, s in enumerate(web, 1)]},
    }
    questions, warnings = _write(mixed, targets, None, None, seen)
    quiz_id = loop_db.create_quiz(lesson_id, questions, targets, None, warnings, kind="review", class_id=class_id)
    return {"quiz_id": quiz_id, "warnings": len(warnings)}


def _write(lesson, targets, counts, before, seen) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Write a quiz, check it against the rules and an independent answer, and keep the best attempt."""
    labels = {f"M{i}": m for i, m in enumerate(targets, 1)}
    wanted = {label: counts[m["id"]] for label, m in labels.items()} if counts else None
    layout = None
    if before:
        # The same ideas together as in the first quiz, one place further on.
        by_id = {m["id"]: label for label, m in labels.items()}
        layout = [sorted({by_id[o["misconception_id"]] for o in q["options"] if o["misconception_id"] in by_id}) for q in before]
        layout = layout[-1:] + layout[:-1]
    prompt = loop_prompts.quiz_prompt(lesson, labels, wanted, [*(before or []), *seen], layout)
    wrong: list[str] = []
    best: tuple[list, list] | None = None  # (questions, warnings) with the fewest warnings so far
    for attempt in range(MOST_ATTEMPTS):
        if best and attempt >= ATTEMPTS:
            break  # usable, though not perfect; more tries are only for quizzes that break a rule
        extra = "\n\nYour last attempt had these problems. Fix them:\n- " + "\n- ".join(wrong) if wrong else ""
        data = llm.complete_json(
            loop_prompts.DESIGNER_SYSTEM, prompt + extra, model=settings.llm_model, temperature=0.4, list_key="questions", quick=True,
        )
        questions = _parse(data, labels)
        wrong = problems(questions, targets, before, seen)
        if wrong:
            continue
        # Shuffle before the check, so the right answer's usual position gives nothing away.
        questions = shuffle(questions, db.new_id())
        warnings, doubted = review(lesson, questions, labels)
        for qid, keys in doubted.items():
            for key in keys:
                fair = drop_links(questions, {qid: [key]})
                if problems(fair, targets, before, seen):  # too few questions would be left on that idea
                    warnings.append({"question_id": qid, "note": f"Option {key} may not show the misunderstanding it's linked to."})
                else:
                    questions = fair
        if best is None or len(warnings) < len(best[1]):
            best = (questions, warnings)
        if not warnings:
            break
        texts = {q["id"]: q["text"] for q in questions}
        wrong = [f"“{texts[w['question_id']]}”: {w['note']}" for w in warnings]
    if best:
        return best
    raise QuizError("The AI couldn't write a quiz that follows the rules. " + wrong[0] + " Try again.")


# ---------------------------------------------------------------- editing and freezing

def edit(quiz: dict[str, Any], questions: list[dict[str, Any]]) -> None:
    parent = loop_db.get_quiz(quiz["parent_id"]) if quiz["parent_id"] else None
    questions = [{**q, "id": f"Q{i}"} for i, q in enumerate(questions, 1)]
    wrong = problems(questions, quiz["misconceptions"], parent["questions"] if parent else None)
    if wrong:
        raise QuizError(" ".join(wrong))
    # A warning describes the old wording, so it goes once the teacher changes that question.
    unchanged = {q["id"] for q, old in zip(questions, quiz["questions"]) if (q["text"], q["options"]) == (old["text"], old["options"])}
    warnings = [w for w in quiz["warnings"] if w["question_id"] in unchanged]
    if not loop_db.update_quiz(quiz["id"], only_draft=True, questions=questions, warnings=warnings):
        raise QuizError("This quiz has already been used, so it can't change. Make a new one instead.")


def freeze(quiz: dict[str, Any]) -> None:
    """Lock the quiz to the lesson version being taught. Freezing twice changes nothing."""
    loop_db.update_quiz(
        quiz["id"], only_draft=True, frozen_at=time.time(), version_id=db.latest_version_id(quiz["lesson_id"])
    )
