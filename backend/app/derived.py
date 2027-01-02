"""Other material made from one checked lesson: an easier and a harder version, notes, a worksheet, slides.

Everything here is written only from the lesson and then compared with it, so the
checking done on the lesson carries over. When the lesson changes, the copies are
marked out of date.
"""

from __future__ import annotations

import re
import unicodedata
import time
from typing import Any

import sqlalchemy as sa

from . import arithmetic, checks, db, figures, jobs, llm
from .config import settings
from .locale_data import language, level, students
from .pipeline import cite_once, clean_markdown, content_hash, normalise_citations
from .plan_prompts import DATA_RULE
from .prompts import VOICE
from .schema import derived
from .scripts import SENTENCE_END, count_words, terms
from .timing import MINUTES, bare, split_sections

ANSWERS_MARK = "=====ANSWERS====="
MAX_SLIDES = 24
NAMES = {"support": "easier version", "stretch": "harder version", "notes": "study notes", "worksheet": "worksheet", "slides": "slides"}


class DerivedError(jobs.JobError):
    pass


SYSTEM = f"""You are an experienced teacher preparing material from a lesson that has already been fact-checked. You
use only what the lesson says: no new facts, names, numbers, dates or claims. You may invent practice
situations and exercise numbers, as long as every answer follows from the lesson.

{VOICE}
{DATA_RULE}"""

COMMON = """LESSON TITLE: {title}
OBJECTIVE: {objective}
STUDENTS: {students}
Write in {language}.

LESSON (a line such as [[FIGURE 1: ...]] stands for a figure):
<<<LESSON
{lesson}
LESSON>>>

"""

PROMPTS = {
    "support": """Rewrite this lesson for students in the same class who find reading or the subject hard. They must reach the same objective.
- Keep the same ## headings and minutes, in the same order, so the whole class works together.
- Sentences of at most 15 words. One idea per sentence. Everyday words, but keep the subject's key terms.
- Start with "## " and the word for Key words in {language}: 5 to 8 terms, each with a plain meaning.
- Break every calculation and procedure into smaller steps, and say what is happening at each step. Don't number the steps of a story or an
  explanation.
- Keep every line such as [[FIGURE 1: ...]] exactly as it is, alone on its line, where its figure belongs.
- Keep all the lesson's content. It should be about as long as the lesson: shorter sentences, but more of them.
- Group sentences into short paragraphs of 2 to 4. Don't put each sentence on its own line.
- In activities and checks, start each task with help on its own line: "**Hint:**", a sentence starter, or a partly finished example. Don't
  give away the answers.
- Keep the equations, the diagrams and the teacher notes. Put a citation such as [S1] once per paragraph, not on every sentence.
Return only the Markdown.""",
    "stretch": """Write harder tasks for students in the same class who already understand this lesson. They work on the same section, in
the same minutes, as everyone else, but they think harder. Don't rewrite the lesson or make its sentences denser.
For each of these sections, in this order:
{headings}
give:
- "heading": copied exactly.
- "start": 1 to 3 short sentences with only what they need before they begin, with the lesson's citations such as [S1].
- "kind": one of "flaw" (a believable argument with one mistake to find and fix), "limit" (a case where the idea stops working or needs a
  condition), "combine" (two ideas from the lesson that only solve the problem together), "transfer" (the idea in a situation the lesson never
  mentions), "defend" (choose between two reasonable positions and answer the best objection). Use at least 3 different kinds.
- Don't make a claim stronger than the lesson does. One example doesn't prove a general rule.
- "task": the task itself, 25 to 90 words, ready to do without the teacher. Give the actual argument, case or situation in full. It needs at
  least two steps of reasoning and can't be answered by copying a sentence. Don't open with "Analyse", "Evaluate", "Discuss" or "Critically".
- "hint": one sentence that gets a stuck student moving without giving the answer away.
- "answer": what a full answer contains, in 2 to 5 sentences, including the mistake students are likely to make. It must follow from the lesson.
Also give "labels": the words for Hint and Answer in {language}.
Return JSON only: {{"labels": {{"hint": "Hint", "answer": "Answer"}}, "sections": [{{"heading": "...", "start": "...", "kind": "flaw", "task": "...", "hint": "...", "answer": "..."}}]}}""",
    "notes": """Write study notes that a student could revise from the week before a test. At most {words} words.
- Start with "# " and the title. Then one sentence saying what the lesson lets you do.
- One ## section per main idea, in the lesson's order: the idea in 2 to 4 short lines, one example, and the mistake to avoid.
- Put comparisons in a table and keep the key equations, dates or terms.
- End with a ## section of 5 quick questions to test yourself, with short answers under them.
- Copy the line of the one or two most useful figures, such as [[FIGURE 1: ...]], exactly, each alone on a line beside what it shows.
- Keep citations such as [S1]. Leave out timings, activities and anything meant for the teacher.
Return only the Markdown.""",
    "worksheet": """Write a worksheet of 8 to 10 tasks for this lesson, on one or two pages.
- Start with "# " and the title. Group the tasks under three ## headings, from remembering, to using the idea, to explaining or judging.
- Give every task a number, counting on across the groups (1, 2, 3 ... to the last). Don't draw lines for answers; they are added later.
- Use new situations, not the lesson's own examples. Every task can be answered from the lesson.
- After the last task write a line with exactly {mark}
- Then the answers, numbered the same way, each with one sentence on why. Recheck every calculation.
Return only the Markdown.""",
    "slides": """Plan the slides a teacher shows while teaching this lesson: 10 to 16 slides.
Each slide has a "kind":
- "idea": one idea. "title" states the idea in up to 9 words; it isn't a topic label. "bullets": 0 to 4 lines of at most 12 words.
- "question": one multiple-choice question for the class. "title" is the question, up to 20 words. "bullets" are 3 or 4 short options without
  letters. "answer" is the number of the right option, counting from 1. The wrong options show mistakes students really make.
- "activity": "title" says what students do. "bullets" are 2 to 5 short steps. "minutes" is how long it takes, as in the lesson.
- "recap": what students can now do, in 2 to 4 lines.
Order: an opening question or puzzle, the ideas with their examples, each followed soon by a "question", the activity, one or two more
questions, then the recap. Use 3 to 5 "question" slides and at least one "activity".
For every slide:
- No Markdown, no citations, and no LaTeX outside "equation" (write x² or H₂O instead). Spell {language} fully, with all its accents and
  punctuation such as é, ñ, ü or ¿.
- "notes": what the teacher says and asks, 40 to 120 words, with answers to listen for. On a question, say why each wrong option tempts.
- "equation": one LaTeX equation without dollar signs, only on an "idea" slide about it. Otherwise "".
- "diagram": to show one of the lesson's figures, its marker such as [[FIGURE 1]], or a Mermaid diagram from the lesson copied exactly. Use each
  figure once, on the slide about it, with at most 2 bullets. Otherwise "".
- "picture": the number of a lesson picture from this list, only on the slide about it. Otherwise 0. {pictures}
Return JSON only: {{"slides": [{{"kind": "idea", "title": "...", "bullets": ["..."], "answer": 0, "minutes": 0, "notes": "...", "equation": "", "diagram": "", "picture": 0}}]}}""",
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
- "contradicts": it says something the lesson says differently, or two parts of the new material can't both be true. Look inside each
  answer too: its explanation must agree with its first sentence.
- "added": it states a fact, name, number, date or claim about the subject that the lesson doesn't state or clearly imply. Invented
  exercise situations and exercise numbers are fine.
- "wrong_answer": an answer or worked step that is wrong, or an option marked right that isn't. Take the tasks and questions one at a time.
  Work out each answer yourself from the lesson before you read the one given, then compare.
- "language": a word from another language that doesn't belong, or a spelling or grammar mistake in {language}.
For each give "excerpt" (the sentence, copied character-for-character from the new material), "note" (one sentence on what is wrong) and
"fix" (the excerpt corrected in {language}, or "" to delete it).

Don't report style, tone, greetings or anything else.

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
        "language": language(lesson)["name"], "lesson": figures.hide(lesson["content"]), "mark": ANSWERS_MARK,
        "words": int(level(lesson)["wpm"] * 6),
        "headings": "\n".join(f"- {h}" for h in HEADING.findall(lesson["content"]) if not timing_optional(h)),
        "pictures": " ".join(f"{i}: {p['caption']}." for i, p in enumerate(pictures(lesson), 1)) or "(This lesson has none.)",
    }


# ---------------------------------------------------------------- making and comparing

@jobs.handler("derive")
def make(lesson_id: str, kind: str) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    if kind not in PROMPTS:
        raise DerivedError("Unknown kind of material.")
    prompt = (COMMON + PROMPTS[kind]).format(**_base(lesson))
    best: tuple[int, str, list | None, list[str]] | None = None
    failed: DerivedError | None = None
    wrong: list[str] = []
    for _ in range(2):  # each try is a long answer, so there is only one retry
        extra = "\n\nYour last attempt had these problems. Fix them and keep the rest:\n- " + "\n- ".join(wrong) if wrong else ""
        try:
            text, slides, bare_words = _write(lesson, kind, prompt + extra)
        except DerivedError as exc:
            failed, wrong = exc, [str(exc)]
            continue
        wrong = rules(lesson, kind, text, slides)
        if bare_words > 4:
            wrong.append(f"{bare_words} words were missing their accents. Spell {language(lesson)['name']} fully.")
        if best is None or len(wrong) < best[0]:
            best = (len(wrong), text, slides, wrong)
        if not wrong:
            break
    if best is None:
        raise failed or DerivedError("The AI returned nothing usable. Try again.")
    _, text, slides, wrong = best
    text, notes = compare(lesson, kind, text)
    if slides is not None:
        slides = _slides_from(text, slides)
        text = ""
    text = figures.show(text, lesson["content"], keep=kind == "support")
    notes += [{"excerpt": "", "note": w} for w in wrong]  # rules it still breaks, for the teacher to judge
    save(lesson, kind, text, slides, notes)
    return {"kind": kind, "notes": len(notes)}


CHALLENGES = ("flaw", "limit", "combine", "transfer", "defend")


def challenges(data: dict[str, Any], lesson: dict[str, Any]) -> tuple[str, list[str]]:
    """The harder version as text, built here so that answers can only ever land in the teacher's notes.

    Returns the kinds of challenge used too, because the rules ask for variety.
    """
    labels = data.get("labels") if isinstance(data.get("labels"), dict) else {}
    hint, answer = (re.sub(r"[*:：>#\n]", "", str(labels.get(k) or d)).strip()[:30] or d for k, d in (("hint", "Hint"), ("answer", "Answer")))
    given = {bare(str(s.get("heading") or "")).casefold(): s for s in data.get("sections") or [] if isinstance(s, dict)}

    def line(value: Any) -> str:
        """One paragraph with no heading, list or quote marks, which could break out of its place."""
        return re.sub(r"^[#>*\-\s]+", "", " ".join(str(value or "").split()))

    out, kinds = [f"# {lesson['title']}"], []
    for heading in HEADING.findall(lesson["content"]):
        s = given.get(bare(heading).casefold())
        if timing_optional(heading) or not s or not line(s.get("task")):
            continue
        kinds.append(s.get("kind") if s.get("kind") in CHALLENGES else "")
        out += [f"## {heading}", line(s.get("start")), line(s["task"])]
        if line(s.get("hint")):
            out.append(f"**{hint}:** {line(s['hint'])}")
        if line(s.get("answer")):
            out.append(f"> **{answer}:** {line(s['answer'])}")
    return "\n\n".join(p for p in out if p), kinds


def _write(lesson: dict[str, Any], kind: str, prompt: str) -> tuple[str, list[dict[str, Any]] | None, int]:
    if kind == "stretch":
        text, _ = challenges(llm.complete_json(SYSTEM, prompt, temperature=0.6, list_key="sections"), lesson)
        if 2 * len(HEADING.findall(text)) < sum(not timing_optional(h) for h in HEADING.findall(lesson["content"])):
            raise DerivedError("The AI returned too few challenges. Try again.")
        text, count = restore_accents(thin_citations(drop_unknown_citations(text, lesson)), lesson)
        return text, None, count
    if kind == "slides":
        slides = read_slides(llm.complete_json(SYSTEM, prompt, temperature=0.4, list_key="slides"), lesson)
        text, count = restore_accents(_slides_text(slides), lesson)
        return text, _slides_from(text, slides), count
    text = normalise_citations(clean_markdown(llm.complete(SYSTEM, prompt, temperature=0.4)))
    if kind == "worksheet":
        text = _join_answers(text, lesson)
    if len(text) < 300:
        raise DerivedError("The AI returned too little text. Try again.")
    if kind == "support":
        text = restore_headings(text, lesson)
    text, count = restore_accents(thin_citations(drop_unknown_citations(text, lesson)), lesson)
    return text, None, count


# ---------------------------------------------------------------- rules, in plain code

_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]+")


def _bare_word(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word.casefold()) if not unicodedata.combining(c))


def restore_accents(text: str, lesson: dict[str, Any]) -> tuple[str, int]:
    """Smaller models sometimes drop accents. Put back those the lesson shows, and count them.
    A word the lesson also uses without the accent (Spanish "como" and "cómo") is left alone."""
    words = {w.casefold() for w in _LATIN.findall(lesson["content"])}
    known: dict[str, str] = {}
    for w in words:
        if _bare_word(w) != w and _bare_word(w) not in words:
            known[_bare_word(w)] = w
    count = 0

    def fix(m: re.Match[str]) -> str:
        nonlocal count
        old = m.group(0)
        new = known.get(old.casefold())
        if not new or not old.isascii():
            return old
        count += 1
        return new.upper() if old.isupper() and len(old) > 1 else new[0].upper() + new[1:] if old[0].isupper() else new

    # Links and code are not prose.
    parts = re.split(r"(```.*?```|\]\([^)]*\)|\$[^$\n]+\$)", text, flags=re.S)
    return "".join(p if i % 2 else _LATIN.sub(fix, p) for i, p in enumerate(parts)), count


HEADING = re.compile(r"^##\s+(?!#)(.+?)\s*$", re.M)


def restore_headings(text: str, lesson: dict[str, Any]) -> str:
    """Give each section the lesson's exact heading, where the model reworded the title or dropped the minutes."""
    wanted = {bare(h).casefold(): h for h in HEADING.findall(lesson["content"])}
    return HEADING.sub(lambda m: f"## {wanted.get(bare(m.group(1)).casefold(), m.group(1))}", text)


_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)]|\||>|#|!\[|\*\*[^*]+:\*\*)")


def thin_citations(text: str) -> str:
    """Join sentences that were put on separate lines, and within a paragraph or list item keep a repeated
    citation only where it last appears. A tag on every sentence is hard to read."""
    out: list[str] = []
    prose: list[str] = []

    def close() -> None:
        # Paragraphs of up to four sentences: a wall of joined lines would be no easier to read.
        for i in range(0, len(prose), 4):
            out.extend([cite_once(" ".join(prose[i:i + 4])), ""] if i + 4 < len(prose) else [cite_once(" ".join(prose[i:i + 4]))])
        prose.clear()

    code = False
    for line in text.split("\n"):
        fence = line.lstrip().startswith("```")
        if fence or code or not line.strip() or _ITEM.match(line) or line.startswith((" ", "\t", "$$")):
            close()
            out.append(line if code or fence else cite_once(line))
            code = code != fence
        else:
            prose.append(line.strip())
    close()
    return "\n".join(out)


def sentence_length(text: str) -> float:
    """Average words per sentence in the prose, in any language."""
    prose = re.sub(r"```.*?```|\$\$.*?\$\$", " ", text, flags=re.S)
    prose = "\n".join(line for line in prose.split("\n") if not re.match(r"\s*(#|\||>|\d+[.)]|[-*] )", line))
    prose = re.sub(r"\[[SBV]\d+\]", "", prose)
    lengths = [n for s in re.split(SENTENCE_END, prose) if s and (n := count_words(s)) > 2]
    return sum(lengths) / len(lengths) if lengths else 0.0


def numbered(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"^\s{0,3}(?:\*\*)?(\d+)[.)]", text, re.M)]


def rules(lesson: dict[str, Any], kind: str, text: str, slides: list[dict[str, Any]] | None = None) -> list[str]:
    """What this material must get right whatever the subject. Checked by code, so it can't be overlooked."""
    found: list[str] = []
    if kind in ("support", "stretch"):
        mine, theirs = HEADING.findall(text), HEADING.findall(lesson["content"])
        missing = [h for h in theirs if h not in mine and not timing_optional(h)]
        if missing:
            found.append(f"These sections of the lesson are missing: {'; '.join(missing)}.")
        elif [h for h in mine if h in theirs] != [h for h in theirs if h in mine]:
            found.append("The sections aren't in the lesson's order.")
        words, full = count_words(text), count_words(lesson["content"])
        if words < 0.7 * full and kind == "support":  # the harder version replaces the text with challenges
            found.append(f"It has {words} words, but the lesson has {full}. Keep all of the lesson's content, about {int(0.85 * full)} words or more.")
        lost = lesson["content"].count("```mermaid") - text.count("```mermaid")
        if lost > 0 and kind == "support":
            found.append(f"{lost} of the lesson's diagrams {'is' if lost == 1 else 'are'} missing.")
    if kind == "stretch":
        found += _too_easy(lesson, text)
    if kind == "support":
        before, after = sentence_length(lesson["content"]), sentence_length(text)
        if before and after > max(0.8 * before, 11):
            found.append(f"It isn't much easier to read: sentences average {after:.0f} words, against {before:.0f} in the lesson. Aim for {min(12, int(0.7 * before))}.")
    if kind == "notes" and count_words(text) > 1.35 * _base(lesson)["words"]:
        found.append(f"The notes are {count_words(text)} words long. Keep them under {_base(lesson)['words']}.")
    if kind == "worksheet":
        tasks, answers = numbered(without_answers(text, lesson)), numbered(answers_of(text, lesson))
        if not 6 <= len(tasks) <= 14 or tasks != list(range(1, len(tasks) + 1)):
            found.append("Number the tasks 1, 2, 3 and so on across the whole sheet, 8 to 10 in total.")
        elif answers != tasks:
            unanswered = [str(t) for t in tasks if t not in answers]
            found.append(f"Task {', '.join(unanswered)} has no answer." if unanswered else "The answers aren't numbered like the tasks.")
    if kind == "slides":
        kinds = [s["kind"] for s in slides or []]
        if len(kinds) < 8:
            found.append(f"There are only {len(kinds)} slides. Make 10 to 16.")
        if kinds.count("question") < 2:
            found.append("Add question slides, each with 3 or 4 options and the number of the right one.")
        if "activity" not in kinds:
            found.append("Add a slide with the activity's steps.")
        long = [s["title"] for s in slides or [] if any(count_words(b) > 16 for b in s["bullets"])]
        if long:
            found.append(f"Shorten the lines on: {'; '.join(long[:4])}. Use at most 12 words each.")
        quiet = sum(count_words(s["notes"]) < 12 for s in slides or [])
        if quiet > len(kinds) // 4:
            found.append(f"{quiet} slides have almost no notes for the teacher.")
    return found


def _emptied(text: str) -> bool:
    """A number with nothing after it, as when all the words of an answer were deleted."""
    return bool(re.search(r"^\s*\d+[.)]\s*$", text, re.M))


def _too_easy(lesson: dict[str, Any], text: str) -> list[str]:
    """Tasks that are thin, copied from the lesson, or left without an answer for the teacher."""
    told = " ".join(terms(lesson["content"]))
    thin, copied, unanswered = [], [], []
    for heading, body in split_sections(text):
        paragraphs = [p for p in body.strip().split("\n\n") if p and not p.startswith((">", "**", "#"))]
        task = paragraphs[-1] if paragraphs else ""
        name = bare(heading)
        if name == "Introduction":
            continue
        if count_words(task) < 15:
            thin.append(name)
        words = terms(task)
        runs = [" ".join(words[i : i + 8]) for i in range(0, max(1, len(words) - 7), 4)]
        if len(words) >= 8 and sum(r in told for r in runs) > len(runs) / 2:
            copied.append(name)
        if "\n>" not in "\n" + body:
            unanswered.append(name)
    return [
        f"{say}: {'; '.join(names)}." for names, say in (
            (thin, "These tasks are too short to do without the teacher"), (copied, "These tasks repeat the lesson instead of going further"), (unanswered, "These tasks have no answer for the teacher"),
        ) if names
    ]


def timing_optional(heading: str) -> bool:
    return MINUTES.search(heading) is None


def _join_answers(text: str, lesson: dict[str, Any]) -> str:
    tasks, mark, answers = text.partition(ANSWERS_MARK)
    tasks = re.sub(r"[ \t]*_{4,}[ \t]*", "", tasks)  # space to write is added when the sheet is printed
    if not mark or len(numbered(tasks)) < 5 or not answers.strip():
        raise DerivedError("The worksheet came back without its answers. Try again.")
    answers = re.sub(r"^\s*#+[^\n]*\n", "", answers.strip() + "\n")  # its own heading, if it added one
    return f"{tasks.strip()}\n\n## {language(lesson)['answers']}\n\n{answers.strip()}"


def _split(text: str, lesson: dict[str, Any]) -> tuple[str, str]:
    tasks, mark, answers = text.rpartition(f"\n## {language(lesson)['answers']}\n")
    return (tasks.rstrip(), answers.strip()) if mark else (text, "")


def without_answers(text: str, lesson: dict[str, Any]) -> str:
    """A worksheet for students: everything before the answers."""
    return _split(text, lesson)[0]


def answers_of(text: str, lesson: dict[str, Any]) -> str:
    return _split(text, lesson)[1]


def answer_space(text: str, lesson: dict[str, Any]) -> dict[int, int]:
    """Writing lines for each task, from the length of its answer. A student's own words are shorter than ours."""
    out: dict[int, int] = {}
    for m in re.finditer(r"^\s{0,3}(?:\*\*)?(\d+)[.)](.*?)(?=^\s{0,3}(?:\*\*)?\d+[.)]|\Z)", answers_of(text, lesson), re.M | re.S):
        out[int(m.group(1))] = max(2, min(5, 1 + len(m.group(2).split()) // 10))
    return out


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
            SYSTEM, COMPARE.format(lesson=figures.plain(lesson["content"]), kind=kind, material=text, language=language(lesson)["name"]),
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
        fixed = text[: span[0]] + fix + text[span[1]:] if span else text
        # A numbered task or answer may be corrected, but never disappear: a gap is worse than a doubtful answer.
        if safe and (fix or p.get("kind") == "added") and numbered(fixed) == numbered(text) and (_emptied(text) or not _emptied(fixed)):
            text = fixed
        elif span:
            notes.append({"excerpt": text[span[0]:span[1]], "note": note or "This differs from the lesson."})
    for s in arithmetic.wrong_sums(text):
        notes.append({"excerpt": s["text"], "note": f"This works out to {s['value']}, not {s['written']}."})
    return text, notes


# ---------------------------------------------------------------- slides

SLIDE_KINDS = ("idea", "question", "activity", "recap")


def pictures(lesson: dict[str, Any]) -> list[dict[str, str]]:
    """The lesson's own pictures with their credits. Slides may use these and no others."""
    found = re.findall(r"!\[([^\]]*)\]\((https://[^)\s]+)\)\s*(?:\*([^\n]*)\*)?", lesson["content"])
    return [{"caption": c, "url": u, "credit": re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", credit or "")} for c, u, credit in found]


def _whole(value: Any) -> int:
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError, OverflowError):
        return 0


def read_slides(data: dict[str, Any], lesson: dict[str, Any]) -> list[dict[str, Any]]:
    diagrams = {_squash(d): d.strip() for d in re.findall(r"```mermaid\s*\n(.*?)```", lesson["content"], re.S)}
    drawn = [m.group(1) for m in figures.BLOCK.finditer(lesson["content"])]
    shown = pictures(lesson)
    out = []
    for s in data.get("slides") or []:
        if not isinstance(s, dict) or not str(s.get("title") or "").strip():
            continue
        kind = s.get("kind") if s.get("kind") in SLIDE_KINDS else "idea"
        bullets = [_line(b, 160) for b in s.get("bullets") or [] if str(b).strip()][:5]
        wanted = figures.HOLD.search(str(s.get("diagram") or "") + "]]")
        figure = drawn[int(wanted.group(1)) - 1] if wanted and 1 <= int(wanted.group(1)) <= len(drawn) else ""
        answer, number = _whole(s.get("answer")), _whole(s.get("picture"))
        if kind == "question":
            bullets = [re.sub(r"^\(?[A-Da-d1-4][.)]\s+", "", b) for b in bullets[:4]]
            if len(bullets) < 3 or not 1 <= answer <= len(bullets):
                kind, answer = "idea", 0  # without a right answer it can only be shown as an idea
        out.append({
            "kind": kind, "title": _line(s["title"], 160 if kind == "question" else 110), "bullets": bullets,
            "answer": answer if kind == "question" else 0, "minutes": min(_whole(s.get("minutes")), 120) if kind == "activity" else 0,
            "notes": re.sub(r"\s*\[[SBV]\d+\]", "", str(s.get("notes") or "")).strip()[:2000],
            "equation": str(s.get("equation") or "").strip().strip("$").strip()[:300],
            # Only a diagram or picture that is really in the lesson, so none is invented here.
            "diagram": figure or diagrams.get(_squash(re.sub(r"^```\w*|```$", "", str(s.get("diagram") or "").strip())), ""),
            "picture": shown[number - 1] if 1 <= number <= len(shown) else None,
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
        "\n".join([
            f"@{i}.title {s['title']}", *(f"@{i}.b{j} {b}" for j, b in enumerate(s["bullets"])),
            *([f"@{i}.right Option {s['answer']} is marked as the right answer; the other options are meant to be wrong."] if s["answer"] else []),
            f"@{i}.notes {' '.join(s['notes'].split())}",
        ])
        for i, s in enumerate(slides)
    )


def _slides_from(text: str, slides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = {(int(i), key): value.strip() for i, key, value in re.findall(r"^@(\d+)\.(title|b\d+|notes)[ \t]*(.*)$", text, re.M)}
    return [
        {
            **s, "title": found.get((i, "title")) or s["title"],
            # Removing an option would move the right answer, so a question keeps all of them.
            "bullets": [b for j, old in enumerate(s["bullets"]) if (b := found.get((i, f"b{j}"), "") or (old if s["answer"] else ""))],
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
