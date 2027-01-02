"""Prompts for the learning loop: misunderstandings, quizzes, repairs and their fact check."""

from __future__ import annotations

import json
from typing import Any

from .locale_data import language, students
from . import figures
from .prompts import source_pack

DESIGNER_SYSTEM = """You are an experienced teacher and assessment designer. You know the specific wrong
ideas students hold in a subject, not just which facts they forget. You write in plain, short
sentences at the students' level. You never use emojis or exclamation marks."""

MISCONCEPTIONS_PROMPT = """Find the wrong ideas students are most likely to still hold after this lesson.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}
STUDENTS: {audience}

{given}

SOURCES:
{sources}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

Return exactly {need} NEW wrong ideas{and_given}.
- "text": the wrong idea in a student's own voice, as one statement that is clearly false,
  e.g. "POST is encrypted, so it is safe for passwords". Not a topic, a question or a skill gap.
- Each must be a different idea, matter to the objective, and be something a multiple-choice
  option could reveal.
- "heading" and "excerpt": the one passage in the lesson that should correct this idea. Copy the
  excerpt character-for-character from the lesson: one or two whole sentences, including any [S#]
  tags, with no headings. If no passage addresses it, use "".
- "source_id" and "source_quote": only if a source above states that people hold this wrong idea or
  explicitly warns against it, give its ID and copy the words exactly. Otherwise use "".

Return JSON only:
{{"misconceptions": [{{"text": "...", "heading": "...", "excerpt": "...", "source_id": "", "source_quote": ""}}]{links_shape}}}"""

FALSE_PROMPT = """These statements were collected as wrong ideas that students hold. A lesson will tell students they are wrong, so a
statement that is actually true would do harm.

SUBJECT: {title}
WHAT THE LESSON TEACHES: {objective}
STUDENTS: {audience}

STATEMENTS:
{statements}

For each, decide exactly as worded:
- "false": a specialist would call it wrong, and could say why in one sentence.
- "true": it is correct, or correct at this level.
- "off_topic": it may be wrong, but a student could believe it and still do what the lesson teaches correctly.
- "repeat": it is the same mistake as an earlier statement in this list, in other words or with another example.
- "unclear": it is debatable, depends on interpretation, or is too vague to be wrong.

Return JSON only: {{"statements": [{{"id": 1, "verdict": "false", "why": "..."}}]}}"""

QUIZ_PROMPT = """Write a 5-question exit quiz that shows which wrong ideas students still hold after this lesson.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}
STUDENTS: {audience}

WRONG IDEAS TO DETECT:
{targets}

LESSON:
<<<LESSON
{lesson}
LESSON>>>
{follow_up}
Rules:
- Exactly 5 questions, 4 options each, exactly one correct according to the lesson.
- A student who holds a wrong idea should be drawn to the option tagged with its ID. Tag an option
  only if a student would choose it because they believe that idea. Sharing a topic isn't enough.
  Otherwise use "" (an ordinary mistake). The correct option always has "".
  A tagged option is the answer to this question that the belief leads to. State only the answer itself:
  never the IDs, "I believe" or "because students think".
- {counts}
- Test understanding in new situations. Don't ask for a sentence from the lesson word for word.
- Every option is plausible, similar in length and clearly different. No "all of the above",
  "none of the above", "both A and B", or options that refer to other options by letter.
- Plain text only: no Markdown, no LaTeX. Write formulas with ordinary characters, e.g. x² + 1.
- Keep each question under 45 words and each option under 18 words, so the quiz fits on one page.
- "explanation": one or two sentences on why the right answer is right.

Return JSON only:
{{"questions": [{{"text": "...", "options": [{{"text": "...", "correct": true, "misconception": ""}}, {{"text": "...", "correct": false, "misconception": "M1"}}], "explanation": "..."}}]}}"""

FOLLOW_UP = """
THIS IS A SECOND QUIZ. Students have already seen the questions below. Test the same wrong ideas
in clearly different situations: change the scenario and what is asked, not just the names. A student who memorised the old answers should gain nothing.
Keep the difficulty the same.
{questions}
"""

REVIEW_PROMPT = """Test this quiz before it is used with students. You haven't been given the answer key.

SOURCES:
{sources}

WRONG IDEAS THE QUIZ LOOKS FOR:
{targets}

QUIZ:
{quiz}

For every question:
- "right": the letters of ALL options a knowledgeable person could defend as correct. Be strict about
  wording: "always", "never", "prevents" or "ensures" can make an option wrong. If no option is
  fully correct, return an empty list.
- "shows": for each option that isn't right, the wrong idea a student must believe to choose it: its ID, or "" if it is only an
  ordinary mistake. Finish this sentence for each: "I choose this because I believe that ...". Give an ID only if the ending is that
  wrong idea. Sharing a topic or a word with it isn't enough, and an option that says the opposite of the idea gets "".
- "note": one short sentence on any problem, or empty.

Return JSON only:
{{"questions": [{{"id": "Q1", "right": ["B"], "shows": {{"A": "M1", "C": "", "D": "M2"}}, "note": ""}}]}}"""

REPAIR_PROMPT = """A class was taught this lesson and then took a short quiz. The quiz suggests some wrong ideas survived.
For each one, repair the passage that was meant to correct it, and write a 5-minute starter for the next class.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}
STUDENTS: {audience}

WHAT STILL NEEDS WORK:
{findings}

SOURCES (cite these by ID):
{sources}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

For each wrong idea:
1. "why": one sentence on how the current passage could leave this idea in place. This is a likely
   explanation, not a proven cause, so say "may" or "might".
2. "repair": text that replaces the passage. Keep what is right in it, name the wrong idea and why
   it fails, and add one concrete example. At most 120 words longer than the original. Same Markdown
   style, no headings. Keep its [S#] tags on the facts they support, and cite any new fact.
3. "starter": Markdown for a 5-minute class opener: a quick prompt that brings the wrong idea out, a
   short corrected explanation, and one check question with its answer. Use bold labels, not headings.
Add nothing the sources or standard knowledge don't support.

Return JSON only:
{{"repairs": [{{"id": "M1", "why": "...", "repair": "...", "starter": "..."}}]}}"""

CHECK_SYSTEM = """You are a meticulous fact-checker. You did not write these texts and have no stake in them.
You judge factual accuracy only, not style."""

CHECK_PROMPT = """Check each text for factual accuracy before a teacher uses it.

SOURCES:
{sources}

TEXTS:
{texts}

A text is "problem" if any statement presented as true is wrong, misleading as worded, or cited to a source
that doesn't say it. It is "ok" if everything is supported by a source or is standard, correct
knowledge. A wrong idea that the text clearly labels as wrong is not a problem.

Return JSON only, one entry per text:
{{"results": [{{"id": "...", "verdict": "ok|problem", "note": "what is wrong and what is correct, or empty"}}]}}"""


def _base(lesson: dict[str, Any]) -> dict[str, str]:
    return {
        "title": lesson["title"], "objective": lesson["objective"],
        "audience": f"{students(lesson)}\nLANGUAGE: write every text students or teachers will read in {language(lesson)['name']}",
        "lesson": figures.plain(lesson["content"]),
    }


def misconceptions_prompt(lesson: dict[str, Any], kept: list[dict[str, Any]], need: int) -> str:
    unlinked = [m for m in kept if not m["excerpt"]]
    given = "The teacher already listed these. Don't repeat them:\n" + "\n".join(
        f"- {m['id']}: {m['text']}" for m in kept
    ) if kept else ""
    return MISCONCEPTIONS_PROMPT.format(
        **_base(lesson), need=need, given=given, sources=source_pack(lesson["research"] or {}),
        and_given=(
            ". Also find the passage that corrects each of these: " + ", ".join(m["id"] for m in unlinked)
        ) if unlinked else "",
        links_shape=', "links": [{"id": "...", "heading": "...", "excerpt": "..."}]' if unlinked else "",
    )


def false_prompt(lesson: dict[str, Any], texts: list[str]) -> str:
    return FALSE_PROMPT.format(
        title=lesson["title"], objective=lesson["objective"], audience=students(lesson), statements="\n".join(f"{i}. {t}" for i, t in enumerate(texts, 1)),
    )


def quiz_prompt(
    lesson: dict[str, Any], labels: dict[str, dict], counts: dict[str, int] | None, seen: list[dict], layout: list[list[str]] | None = None,
) -> str:
    """`layout` names the ideas each question must include. Models write well and count badly, so the counting is done for them."""
    if layout:
        rule = "Tagged options, question by question. Use exactly these IDs, one option each, and no others: " + "; ".join(
            f"question {i}: {', '.join(ids) or 'none'}" for i, ids in enumerate(layout, 1)
        )
    elif counts:
        rule = "Number of questions that must include a tagged option for each idea: " + ", ".join(
            f"{label} exactly {n}" for label, n in counts.items()
        )
    else:
        rule = "Each wrong idea is tagged in at least 2 different questions."
    return QUIZ_PROMPT.format(
        **_base(lesson),
        targets="\n".join(f"- {label}: {m['text']}" for label, m in labels.items()),
        counts=rule + ". One question may test more than one idea.",
        follow_up=FOLLOW_UP.format(questions="\n".join(f"- {q['text']}" for q in seen)) if seen else "",
    )


def review_prompt(lesson: dict[str, Any], questions: list[dict[str, Any]], labels: dict[str, dict]) -> str:
    # The links aren't shown, so the checker has to work out for itself what each option reveals.
    def option(o: dict[str, Any]) -> str:
        return f"  {o['key']}. {o['text']}"

    return REVIEW_PROMPT.format(
        sources=source_pack(lesson["research"] or {}),
        targets="\n".join(f"- {label}: {m['text']}" for label, m in labels.items()),
        quiz="\n\n".join(f"{q['id']}. {q['text']}\n" + "\n".join(option(o) for o in q["options"]) for q in questions),
    )


def repair_prompt(lesson: dict[str, Any], findings: list[dict[str, Any]]) -> str:
    blocks = [
        f"{f['label']}: \"{f['text']}\"\nEvidence: {f['evidence']}\nPassage to repair: "
        + (json.dumps(f["excerpt"], ensure_ascii=False) if f["excerpt"] else "(none linked; return \"\" for repair)")
        for f in findings
    ]
    return REPAIR_PROMPT.format(**_base(lesson), findings="\n\n".join(blocks), sources=source_pack(lesson["research"] or {}))


def check_prompt(lesson: dict[str, Any], texts: dict[str, str]) -> str:
    return CHECK_PROMPT.format(
        sources=source_pack(lesson["research"] or {}),
        texts="\n\n".join(f"[{key}]\n<<<\n{text}\n>>>" for key, text in texts.items()),
    )
