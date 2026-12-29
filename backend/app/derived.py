"""Other material made from one checked lesson: an easier and a harder version, notes, a worksheet, slides.

Everything here is written only from the lesson and then compared with it, so the
checking done on the lesson carries over. When the lesson changes, the copies are
marked out of date.
"""

from __future__ import annotations

import re
import time
from typing import Any

import sqlalchemy as sa

from . import arithmetic, checks, db, jobs, llm
from .config import settings
from .locale_data import language, level, students
from .pipeline import clean_markdown, content_hash, normalise_citations
from .plan_prompts import DATA_RULE
from .schema import derived

ANSWERS_MARK = "=====ANSWERS====="
MAX_SLIDES = 24


class DerivedError(jobs.JobError):
    pass


SYSTEM = f"""You are an experienced teacher preparing material from a lesson that has already been fact-checked. You
use only what the lesson says: no new facts, names, numbers, dates or claims. You may invent practice
situations and exercise numbers, as long as every answer follows from the lesson. No hype, no emojis,
no exclamation marks. {DATA_RULE}"""

COMMON = """LESSON TITLE: {title}
OBJECTIVE: {objective}
STUDENTS: {students}
Write in {language}.

LESSON:
<<<LESSON
{lesson}
LESSON>>>

"""

PROMPTS = {
    "support": """Rewrite this lesson for students in the same class who find reading or the subject hard. They must reach the same objective.
- Keep the same ## headings and minutes, in the same order, so the whole class works together.
- Sentences of at most 15 words. One idea per sentence. Everyday words, but keep the subject's key terms.
- Start with "## " and the word for Key words in {language}: 5 to 8 terms, each with a plain meaning.
- Break every worked example into smaller steps, and say what is happening at each step.
- In activities and checks, add help: sentence starters, a partly finished example, or a hint per task. Don't give away the answers.
- Keep citations such as [S1] on the facts they support, the equations, the diagrams and the teacher notes.
Return only the Markdown.""",
    "stretch": """Rewrite this lesson for students in the same class who are ready for more. They must reach the same objective and go deeper.
- Keep the same ## headings and minutes, in the same order, so the whole class works together.
- Shorten explanations they will find easy. Use the time for harder thinking about the same ideas: combining two ideas, finding the
  limits of a rule, judging a flawed argument, or explaining a result in another way.
- Make activities and checks more open and demanding, with full answers that follow from the lesson.
- Go deeper, not wider: no new facts or topics.
- Keep citations such as [S1] on the facts they support, the equations, the diagrams and the teacher notes.
Return only the Markdown.""",
    "notes": """Write study notes that a student could revise from the week before a test. At most {words} words.
- Start with "# " and the title. Then one sentence saying what the lesson lets you do.
- One ## section per main idea, in the lesson's order: the idea in 2 to 4 short lines, one example, and the mistake to avoid.
- Put comparisons in a table and keep the key equations, dates or terms.
- End with a ## section of 5 quick questions to test yourself, with short answers under them.
- Keep citations such as [S1]. Leave out timings, activities and anything meant for the teacher.
Return only the Markdown.""",
    "worksheet": """Write a worksheet of 8 to 10 tasks for this lesson, on one or two pages.
- Start with "# " and the title. Group the tasks under three ## headings, from remembering, to using the idea, to explaining or judging.
- Give every task a number, counting on across the groups. Leave a line of underscores where students write.
- Use new situations, not the lesson's own examples. Every task can be answered from the lesson.
- After the last task write a line with exactly {mark}
- Then the answers, numbered the same way, each with one sentence on why. Recheck every calculation.
Return only the Markdown.""",
    "slides": """Plan the slides a teacher shows while teaching this lesson: 8 to 16 slides.
- One idea per slide. "title" states the idea in up to 9 words. It isn't a topic label.
- "bullets": 0 to 4 lines of at most 12 words each. Slides support the teacher; they aren't the lesson. Plain text, no Markdown, no
  LaTeX (write x² or H₂O with ordinary characters), no citations.
- "notes": what the teacher says and asks on this slide, 40 to 120 words, with answers to listen for.
- "equation": one LaTeX equation without dollar signs, only if the slide is about it. Otherwise "".
- "diagram": copy a Mermaid diagram from the lesson exactly, only if the slide is about it. Otherwise "".
- Include the opening question, each main idea with its example, the activity instructions, the check questions (answers only in notes)
  and a closing slide.
Return JSON only: {{"slides": [{{"title": "...", "bullets": ["..."], "notes": "...", "equation": "", "diagram": ""}}]}}""",
}
KINDS = tuple(PROMPTS)

COMPARE = """Compare the new material with the lesson it was made from. The lesson has been fact-checked and is the only authority.

LESSON:
<<<LESSON
{lesson}
LESSON>>>

NEW MATERIAL ({kind}):
<<<MATERIAL
{material}
MATERIAL>>>

Report only these problems:
- "contradicts": it says something the lesson says differently.
- "added": it states a fact, name, number, date or claim about the subject that the lesson doesn't state or clearly imply. Invented
  exercise situations and exercise numbers are fine.
- "wrong_answer": an answer or worked step that is wrong. Work out every answer yourself.
For each give "excerpt" (the sentence, copied character-for-character from the new material), "note" (one sentence on what is wrong) and
"fix" (the excerpt corrected in {language}, or "" to delete it).

Return JSON only: {{"problems": [{{"kind": "added", "excerpt": "...", "note": "...", "fix": "..."}}]}}
Return an empty list if there are none."""


def _lesson(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise DerivedError("Lesson not found.")
    if not lesson["content"].strip():
        raise DerivedError("Write the lesson first.")
    return lesson


def _base(lesson: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": lesson["title"], "objective": lesson["objective"], "students": students(lesson),
        "language": language(lesson)["name"], "lesson": lesson["content"], "mark": ANSWERS_MARK,
        "words": int(level(lesson)["wpm"] * 6),
    }


# ---------------------------------------------------------------- making and comparing

@jobs.handler("derive")
def make(lesson_id: str, kind: str) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    if kind not in PROMPTS:
        raise DerivedError("Unknown kind of material.")
    prompt = (COMMON + PROMPTS[kind]).format(**_base(lesson))
    slides = None
    if kind == "slides":
        data = llm.complete_json(SYSTEM, prompt, temperature=0.4, list_key="slides")
        slides = read_slides(data, lesson)
        text = _slides_text(slides)
    else:
        text = normalise_citations(clean_markdown(llm.complete(SYSTEM, prompt, temperature=0.4)))
        if kind == "worksheet":
            text = _join_answers(text, lesson)
        if len(text) < 300:
            raise DerivedError("The AI returned too little text. Try again.")
        text = drop_unknown_citations(text, lesson)
    text, notes = compare(lesson, kind, text)
    if slides is not None:
        slides = _slides_from(text, slides)
        text = ""
    save(lesson, kind, text, slides, notes)
    return {"kind": kind, "notes": len(notes)}


def _join_answers(text: str, lesson: dict[str, Any]) -> str:
    tasks, mark, answers = text.partition(ANSWERS_MARK)
    if not mark or len(re.findall(r"^\s*(?:\*\*)?\d+[.)]", tasks, re.M)) < 5 or not answers.strip():
        raise DerivedError("The worksheet came back without its answers. Try again.")
    answers = re.sub(r"^\s*#+[^\n]*\n", "", answers.strip() + "\n")  # its own heading, if it added one
    return f"{tasks.strip()}\n\n## {language(lesson)['answers']}\n\n{answers.strip()}"


def without_answers(text: str, lesson: dict[str, Any]) -> str:
    """A worksheet for students: everything before the answers."""
    return text.rpartition(f"\n## {language(lesson)['answers']}\n")[0].rstrip() or text


def drop_unknown_citations(text: str, lesson: dict[str, Any]) -> str:
    known = set(checks.cited_ids(lesson["content"]))
    for i in checks.cited_ids(text):
        if i not in known:
            text = re.sub(rf"\s*\[{i}\]", "", text)
    return text


def compare(lesson: dict[str, Any], kind: str, text: str) -> tuple[str, list[dict[str, str]]]:
    """Fix differences from the lesson. Anything that can't be fixed in place is returned for the teacher."""
    notes: list[dict[str, str]] = []
    try:
        data = llm.complete_json(
            SYSTEM, COMPARE.format(lesson=lesson["content"], kind=kind, material=text, language=language(lesson)["name"]),
            model=settings.qc_model, temperature=0.1, reason=True, list_key="problems",
        )
    except llm.LLMError:
        data, notes = {}, [{"excerpt": "", "note": "This couldn't be compared with the lesson. Check it yourself."}]
    for p in data.get("problems") or []:
        if not isinstance(p, dict):
            continue
        excerpt, fix, note = (str(p.get(k) or "").strip() for k in ("excerpt", "fix", "note"))
        span = checks.find_span(text, excerpt)
        safe = span and len(fix) <= 2 * len(excerpt) + 200 and not re.search(r"^#{1,6}\s", excerpt + "\n" + fix, re.M)
        # Deleting an answer would leave a task without one, so that is left to the teacher.
        if safe and (fix or p.get("kind") == "added"):
            text = text[: span[0]] + fix + text[span[1]:]
        elif span:
            notes.append({"excerpt": text[span[0]:span[1]], "note": note or "This differs from the lesson."})
    for s in arithmetic.wrong_sums(text):
        notes.append({"excerpt": s["text"], "note": f"This works out to {s['value']}, not {s['written']}."})
    return text, notes


# ---------------------------------------------------------------- slides

def read_slides(data: dict[str, Any], lesson: dict[str, Any]) -> list[dict[str, Any]]:
    diagrams = {_squash(d): d.strip() for d in re.findall(r"```mermaid\s*\n(.*?)```", lesson["content"], re.S)}
    out = []
    for s in data.get("slides") or []:
        if not isinstance(s, dict) or not str(s.get("title") or "").strip():
            continue
        out.append({
            "title": _line(s["title"], 110), "bullets": [_line(b, 160) for b in s.get("bullets") or [] if str(b).strip()][:5],
            "notes": re.sub(r"\s*\[[SBV]\d+\]", "", str(s.get("notes") or "")).strip()[:2000],
            "equation": str(s.get("equation") or "").strip().strip("$").strip()[:300],
            # Only a diagram that is really in the lesson, so none is invented here.
            "diagram": diagrams.get(_squash(re.sub(r"^```\w*|```$", "", str(s.get("diagram") or "").strip())), ""),
        })
    if len(out) < 4:
        raise DerivedError("The AI returned too few slides. Try again.")
    return out[:MAX_SLIDES]


def _line(value: Any, most: int) -> str:
    text = " ".join(re.sub(r"\s*\[[SBV]\d+\]|\*\*|`|^[-•]\s*", "", str(value)).split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + "…"


def _squash(text: str) -> str:
    return "".join(text.split())


def _slides_text(slides: list[dict[str, Any]]) -> str:
    """Slides as text, so they are compared with the lesson like everything else."""
    return "\n\n".join(
        "\n".join([f"@{i}.title {s['title']}", *(f"@{i}.b{j} {b}" for j, b in enumerate(s["bullets"])), f"@{i}.notes {' '.join(s['notes'].split())}"])
        for i, s in enumerate(slides)
    )


def _slides_from(text: str, slides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = {(int(i), key): value.strip() for i, key, value in re.findall(r"^@(\d+)\.(title|b\d+|notes)[ \t]*(.*)$", text, re.M)}
    return [
        {
            **s, "title": found.get((i, "title")) or s["title"],
            "bullets": [b for b in (found.get((i, f"b{j}"), "") for j in range(len(s["bullets"]))) if b],
            "notes": found.get((i, "notes"), ""),
        }
        for i, s in enumerate(slides)
    ]


# ---------------------------------------------------------------- storage

def save(lesson: dict[str, Any], kind: str, content: str, slides: list | None, notes: list) -> None:
    c = derived.c
    with db.write() as conn:
        conn.execute(derived.delete().where(c.lesson_id == lesson["id"], c.kind == kind))
        conn.execute(derived.insert().values(
            id=db.new_id(), lesson_id=lesson["id"], kind=kind, content=db.clean(content), slides=db.clean(slides), notes=db.clean(notes),
            content_hash=content_hash(lesson["content"]), created_at=time.time(),
        ))


def _out(row: dict[str, Any], lesson: dict[str, Any]) -> dict[str, Any]:
    keep = {k: row[k] for k in ("kind", "content", "slides", "notes", "created_at")}
    return {**keep, "stale": row["content_hash"] != content_hash(lesson["content"])}


def listing(lesson: dict[str, Any]) -> list[dict[str, Any]]:
    with db.read() as conn:
        rows = db.many(conn, sa.select(derived).where(derived.c.lesson_id == lesson["id"]))
    return [_out(r, lesson) for r in sorted(rows, key=lambda r: KINDS.index(r["kind"]))]


def get(lesson: dict[str, Any], kind: str) -> dict[str, Any] | None:
    with db.read() as conn:
        row = db.one(conn, sa.select(derived).where(derived.c.lesson_id == lesson["id"], derived.c.kind == kind))
    return _out(row, lesson) if row else None


def edit(lesson: dict[str, Any], kind: str, content: str) -> bool:
    """The teacher's own changes. Notes about passages they changed go away."""
    with db.write() as conn:
        c = derived.c
        row = db.one(conn, sa.select(derived).where(c.lesson_id == lesson["id"], c.kind == kind).with_for_update())
        if row is None or kind == "slides":
            return False
        notes = [n for n in row["notes"] if n["excerpt"] and checks.find_span(content, n["excerpt"])]
        conn.execute(derived.update().where(c.id == row["id"]).values(content=db.clean(content), notes=notes))
    return True


def delete(lesson: dict[str, Any], kind: str) -> bool:
    with db.write() as conn:
        return conn.execute(derived.delete().where(derived.c.lesson_id == lesson["id"], derived.c.kind == kind)).rowcount == 1
