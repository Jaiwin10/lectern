"""Prompts for the writer and the two independent reviewers."""

from __future__ import annotations

import json
from typing import Any

from . import figures
from .locale_data import language, level, mistake_label, students
from .plan_prompts import DATA_RULE, FORMS, earlier, subject_of


def source_pack(research: dict[str, Any], chars_each: int = 3000) -> str:
    blocks = []
    for s in research.get("web", []):
        blocks.append(
            f"[{s['id']}] {s['title']}\nURL: {s['url']}\nPublisher type: {s['tier_label']}\n"
            f"Excerpt:\n\"\"\"\n{s['content'][:chars_each]}\n\"\"\""
        )
    for b in research.get("books", []):
        meta = ", ".join(x for x in [", ".join(b.get("authors", [])), b.get("publisher", ""), b.get("year", "")] if x)
        desc = b.get("description") or "(no description available)"
        blocks.append(f"[{b['id']}] BOOK: {b['title']} ({meta})\nURL: {b['url']}\nPublisher description:\n\"\"\"\n{desc[:900]}\n\"\"\"")
    return "\n\n".join(blocks)


def video_pack(research: dict[str, Any]) -> str:
    lines = []
    for v in research.get("videos", []):
        dur = f", {round(v['duration_sec'] / 60)} min" if v.get("duration_sec") else ""
        lines.append(f"[{v['id']}] \"{v['title']}\" by {v.get('channel') or 'unknown'}{dur}\n     {v['url']}")
    return "\n".join(lines) or "(none found; leave out the watch section)"


# ---------------------------------------------------------------- writer

VOICE = """How you write:
- In the register of a well-edited textbook or a properly drafted professional document: formal, clear, courteous and natural, as an
  educated native speaker writes. Complete, grammatical sentences. No slang, jokes, contractions, rhetorical questions in running
  text, dramatic scenes or chatty remarks such as "Let's" or "You might wonder".
- State things directly. "A functional dependency exists when one attribute determines another", not "Think of it as a secret link".
  Use an analogy only when it is exact and familiar, and say where it stops holding.
- Choose the ordinary, precise word. Never a strange pairing, an inflated verb or a noun pile such as "interface expectations" or
  "structural legacy". If a sentence would sound odd read aloud by a teacher, rewrite it.
- Develop each paragraph: say the point, explain the reason or mechanism, support it with an example or evidence, and link it to what
  comes next. Use connecting words such as therefore, however, for example and as a result. Mix sentence lengths and keep
  nearly all of them under 28 words. No strings of short, choppy sentences.
- Define each technical term the first time it is used, then use the same term every time.
- No filler openings ("In today's world"), no hype, no emojis, no exclamation marks. Never say "delve", "dive into", "crucial",
  "landscape", "unlock", "tapestry", "game-changer" or their equivalents in other languages."""

WRITER_SYSTEM = f"""You are a respected teacher of this subject and the author of its standard textbook. A colleague will teach
directly from what you write and give it to students to keep, so it must be correct, complete, clear and ready to use.

{VOICE}
- For young students the same care applies with short sentences and everyday words.
- Accuracy over flourish. If the sources don't support a detail and you aren't certain of it, leave
  it out. Never use "always", "never" or "only" unless it is literally true.
{DATA_RULE}"""

WRITER_PROMPT = """Write a complete lesson in Markdown, entirely in {language}.

LESSON TITLE: {title}
SUBJECT: {subject}. Use this subject's meaning of every term, its notation, its methods and its standard kind of example throughout.
LEARNING OBJECTIVE: {objective}
STUDENTS: {audience}
How to write for them: {style}
COUNTRY OR CURRICULUM: {country}
LENGTH: {minutes} minutes
{earlier}
SECTIONS. Use exactly these ## headings, in this order, including the minutes in brackets with "min" as shown:
{sections}

THE LESSON MUST ANSWER THESE QUESTIONS from the sources given for each:
{needs}

WRONG IDEAS STUDENTS OFTEN HOLD. Correct each one in the section where it fits best, after the explanation it belongs to and never as the first
thing in a section, in a box of its own on one line:
> **{mistake}:** "the wrong idea in quotation marks" Then one to three sentences: why it seems right, and why it fails.
Never state a wrong idea anywhere else as if it were true. If it is partly true, say which part.
{ideas}

USE THESE FORMS where they help the subject:
{forms}

SOURCES (cite by ID):
{sources}
{images}
VERIFIED VIDEOS (use only these, exact URLs):
{videos}

Before the first section write "# {title}", then three lines, with these labels translated into {language}:
**Learning objective:** <restated for students>
**Time:** {minutes} min
**Before you start:** <what students need to know or have>

Layout:
- Paragraphs of 3 to 5 connected sentences. Put steps, parts and comparisons in a list or table, introduced by a full sentence that says
  what it shows. Use ### subheadings when a section has more than one part. Bold a key term where it is defined, and nowhere else.
- Say each thing once. Leave out sentences that only announce what comes next or repeat what was said.
- Aim for the upper end of the number of words given for a section, and fill it with explanation, never with padding.

What each kind of section contains:
- Never write the words "Why it seems right" or "Why it fails". Explain it in natural sentences.
- Code blocks are only for code and what it prints. Write the steps of a worked example as a numbered list, with tables or equations between them.
- Never name the format you write in, such as Markdown, LaTeX or "the table below in Markdown". Say "the formula" or "the table".
- Never mention a photo, picture, handout or video that isn't in the lesson text itself.
- Don't draw diagrams or write Mermaid. Figures are made from your text afterwards and placed beside it.
- hook: a proper introduction in one or two paragraphs: a real situation from this subject in which the topic is needed, what goes wrong or stays
  unexplained without it, and what this lesson will establish.
- refresher: a short task that brings back a wrong idea from an earlier lesson and lets students correct it, then the right idea in two sentences.
- explain: a precise definition; how it works or why it is so, step by step; at least one fully explained example with real names and values;
  what follows from it or where it is used; and how it differs from what it is confused with. A student who missed the class
  should understand it from the text alone.
- example: state the problem in full with all its data, then solve it in numbered steps, each with its working and the reason for it, then the
  result and how to check it. Choose one that needs every step of the method, never a lucky case that ends early. Show the actual material and
  what it becomes after each step: the table with its rows, the equation with its numbers, the sentence, the code, the array or the
  facts of the case. Data with rows and
  columns is always a Markdown table, at the start and after each step, never a list inside a sentence. Recheck each value.
- practice: 3 to 5 tasks of rising difficulty, then "### " and the word for Answers, with every answer worked out.
- activity: numbered steps students follow, what they need, what they should notice, and how they check it. They must DO what
  the objective says. Include a version for a class with no computers or equipment.
- discussion: an open question worth arguing about, 2 or 3 follow-up prompts, and points a good discussion reaches.
- check: 5 numbered questions mixing recall, application and explanation, then "### " and the word for Answer key, with each answer and
  its reason. No question may depend on something the lesson doesn't teach.
- recap: 3 to 5 bullets that restate what students can now do or explain.
- watch: 2 or 3 of the verified videos as "- [Title](url), Channel: why to watch it [V1]". Skip the section if none fit.
The lesson is also printed for students, so anything only the teacher should see, such as an answer to listen for, goes in a
"> **Teacher note:**" quote and never in an ordinary paragraph.
You may add up to three "> **Teacher note:**" lines (label translated) with practical advice: what to listen for, a likely question, or how to adapt.

CITATIONS: after each sentence that states a fact from a source, add its ID, e.g. "... in the chloroplasts [S2]." One bracket per ID.
Never cite in the lines above the first section, in tasks or in headings.
An example with values you made up says so ("Suppose a farmer ..."), has no citation, and is never called measured, recorded or real. A source's
real numbers stay with the place, people and year they belong to. Never move them into an invented example.
Cite a source only for what its text says. Never invent sources, URLs, statistics, quotations, names or dates. No reference list.

Return only the Markdown lesson."""


# ---------------------------------------------------------------- length pass

EXPAND_PROMPT = """One section of your lesson has too little material for its {planned:g} minutes. Rewrite it in {language}.

LESSON: {title}
SUBJECT: {subject}
OBJECTIVE: {objective}
STUDENTS: {audience}

THE SECTION NOW ({words} words):
<<<
## {heading}
{body}
>>>

Write a fuller version of about {target} words, in the same formal and natural style. Keep what is good and add depth a teacher would value:
- how or why it works, step by step, where the section only states that it does,
- a second concrete example that differs from the first in an instructive way,
- the reasoning behind a step or rule, not only the step,
- a comparison with what it is easily confused with, or a case where the idea stops applying,
- a question to put to the class.
The section is also printed for students. Anything only the teacher should see, such as the answer to listen for, goes in its own
"> **Teacher note:**" quote (label translated into {language}), never in an ordinary paragraph.
Every new example must be physically and logically right when followed step by step. Leave one out rather than guess.
Don't pad, repeat yourself, or repeat other sections. Recheck every value and calculation.
Cite the sources the same way ([S1]) and only for what they say. Add nothing the sources or standard knowledge don't support.

THE LESSON'S SECTIONS: {outline}

SOURCES:
{sources}

Return only the section in Markdown, starting with its exact ## heading line."""


def thin_sections(timing: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        s for s in timing["sections"]
        if s["kind"] == "reading" and not s["optional"] and s["planned"] and s["reading"] < s["planned"] * 0.7
    ]


def expand_prompt(lesson: dict[str, Any], section: dict[str, Any], heading: str, body: str, timing: dict[str, Any]) -> str:
    # Time already filled by code, tables and pictures doesn't need words as well.
    other = section["reading"] - section["words"] / timing["wpm"]
    return EXPAND_PROMPT.format(
        title=lesson["title"], subject=subject_of(lesson.get("plan") or {}, lesson), objective=lesson["objective"], audience=students(lesson), language=language(lesson)["name"],
        planned=section["planned"], words=section["words"], heading=heading, body=body.strip(),
        target=max(int((section["planned"] - other) * timing["wpm"]), section["words"] + 60),
        outline="; ".join(s["heading"] for s in timing["sections"]), sources=source_pack(lesson["research"], 2500),
    )


# ---------------------------------------------------------------- QC layer 1

FACTS_SYSTEM = f"""You are a meticulous technical fact-checker. You did not write this lesson and you
have no stake in it. Be skeptical: a claim is "supported" only if a provided source excerpt
actually says it. You judge facts and sources only, not teaching style.
{DATA_RULE}"""

ISSUE_RULES = """For each issue, "excerpt" MUST be copied character-for-character from the lesson
(one sentence up to one short paragraph, keep the Markdown and any [S#] tags exactly), because
the tool finds it by exact match. Write the "fix" so it can be applied without further editing:
- "replace": "text" is a drop-in replacement for the excerpt, in the same Markdown style.
- "insert_after": "text" is new Markdown to insert after the excerpt (excerpt = the anchor).
- "none": only when the problem cannot be fixed by a local edit; then "text" is "".
Keep fixes small and specific. Never invent sources; reuse existing [S#] IDs where they apply."""

CLAIMS_PROMPT = """Check EVERY factual claim in the passage below. It is part of a longer lesson.

LESSON TITLE: {title}
STUDENTS: {audience}
{country}
SOURCES THE LESSON WAS WRITTEN FROM:
{sources}

PASSAGE:
<<<PASSAGE
{passage}
PASSAGE>>>

List every statement presented as true: definitions, numbers, dates, names, causes, comparisons, rules, worked steps,
calculations, code behaviour, quotations and quiz answers. Go sentence by sentence and don't sample.
Before you judge a claim, test it:
- Number, date, index or amount: work it out again from the surrounding text, or compare it with the source digit by digit.
- Direction or order (more/less, before/after, left/right, causes/caused by, increases/decreases): say the opposite to
  yourself and check which one is true.
- Name, term, law section, category or step: ask whether it belongs to something else with a similar name.
- Every step of a worked example or trace must follow from the step before it.
A sentence can sound right and carry a citation and still be wrong. Skip instructions to students,
opinions, invented scenarios, and wrong ideas that the text clearly labels as wrong.

Judge each claim exactly as worded, including "always", "never", "only", "first", "all" and cause-and-effect words:
- "supported": a source above states it (list the IDs).
- "well_established": no source above states it, but it is correct as worded and a specialist would accept it without question.
  Use this for true statements even if the citation on them is wrong; report the citation separately.
- "unsupported": specific (a number, date, name, quotation or finding), not in the sources, and you are NOT certain it is true.
- "misleading": roughly true but worded so that students would learn something wrong.
- "incorrect": wrong. Compare numbers, directions and order with the sources carefully.
Don't mark a correct simplification that suits these students as misleading.

"wrong_citations": IDs cited on this sentence whose text doesn't support it, or [] if the citations are fine. A source supports a
sentence if it backs the main fact; it needn't mention every detail or a general remark around it.
"excerpt": the sentence containing the claim, copied character-for-character, with its Markdown and [S1] tags.
Only when the verdict is unsupported, misleading or incorrect, also give:
- "note": what is wrong and what is right, in one sentence.
- "fix": the excerpt rewritten correctly, in {language}, changing as little as possible. Use only citations whose source says it.

Return JSON only:
{{"claims": [{{"claim": "short restatement", "verdict": "supported", "sources": ["S1"], "wrong_citations": [], "excerpt": "...", "note": "", "fix": ""}}]}}"""

OVERALL_PROMPT = """The individual claims in this lesson are being checked separately. Look at the lesson as a whole.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}

SOURCES:
{sources}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

1. "source_review": for each source ID, rate relevance and reliability (high/medium/low) with a short reason.
2. "gaps": places where the lesson contradicts itself, leaves out something the objective needs, or presents one side
   of a real disagreement among experts as settled. Empty if none.
3. "summary": 2 sentences on how far a teacher can rely on this lesson.

Return JSON only:
{{"summary": "...", "source_review": [{{"source_id": "S1", "relevance": "high", "reliability": "high", "note": "..."}}], "gaps": ["..."]}}"""


# ---------------------------------------------------------------- QC layer 2

TEACHING_SYSTEM = """You are a senior instructional designer reviewing a colleague's lesson before it
goes to learners. You have not seen the research behind it and you do not judge factual accuracy;
a separate fact-checker does that. You judge whether this lesson will get the stated audience to
the learning objective in the time given. Be concrete and constructive, never generic."""

TEACHING_PROMPT = """Review the teaching quality of this lesson.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}
STUDENTS: {audience}
LANGUAGE: {language}. Write fixes in this language and everything else in English.

TIMING MEASURED BY THE TOOL ({wpm} words/min reading; activities take their planned time):
{timing}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

Do the following:
1. OBJECTIVE COVERAGE. Split the objective into its parts: each action verb with its concept
   (e.g. "explain GET", "distinguish 4xx from 5xx"). For each part say whether the lesson
   teaches it fully, partially or not at all, where, and whether the activity or knowledge
   check makes the learner actually practise that verb.
2. RUBRIC. Score 1 to 5 (5 = ready to teach as is) with a one-sentence reason for:
   objective alignment, clarity, structure and flow, examples, practical application,
   assessment quality, engagement, time fit.
3. STRENGTHS. 2 or 3 specific things that work well.
4. ISSUES. Missing or weak explanations, examples, practice or assessment; unclear wording;
   jargon used before it is defined; a structure that breaks the flow; timing problems;
   examples or tasks that wouldn't work in an ordinary classroom, or assume one country's culture.
{issue_rules}

Return JSON only, exactly in this shape:
{{
  "summary": "2-3 sentences: is this ready to teach, and what most needs to change",
  "coverage": [{{"component": "...", "coverage": "full|partial|missing", "where": "section heading", "practiced": true, "note": "..."}}],
  "rubric": [{{"dimension": "Objective alignment", "score": 4, "reason": "..."}}],
  "strengths": ["..."],
  "issues": [{{"severity": "high|medium|low", "category": "alignment|clarity|structure|example|practice|assessment|timing", "location": "section heading", "excerpt": "...", "problem": "...", "suggestion": "...", "fix": {{"type": "replace|insert_after|none", "text": "..."}}}}]
}}"""


# ---------------------------------------------------------------- AI-assisted fix

REVISE_SYSTEM = """You are an editor making one requested change to a lesson. Change as little as
possible, keep everything else exactly as it is, keep all [S#]/[B#]/[V#] citations, keep the
"(N min)" times on the headings, and keep each line such as [[FIGURE 1: ...]] where it is."""

REVISE_PROMPT = """Make this change to the lesson.

PROBLEM: {problem}
SUGGESTED CHANGE: {suggestion}
WHERE: {location}
{excerpt_line}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

Return the complete revised lesson in Markdown only, with no commentary and no code fence."""


def writer_prompt(lesson: dict[str, Any], plan: dict[str, Any], ideas: list[dict[str, Any]]) -> str:
    research = lesson["research"]
    coverage = {c["id"]: c for c in research.get("coverage", [])}

    def need(n: dict[str, Any]) -> str:
        c = coverage.get(n["id"], {})
        if c.get("status") in ("full", "partial"):
            gap = f" Not covered: {c['missing']}. Leave that out unless it is standard knowledge." if c["status"] == "partial" and c["missing"] else ""
            return f"- {n['question']} (sources {', '.join(c['sources'])}).{gap}"
        return f"- {n['question']} (no source found: state only what is standard knowledge, without a citation)"

    def section(s: dict[str, Any]) -> str:
        if s["kind"] == "watch":
            return f"## {s['title']}   [watch, not counted in the time]"
        # The text is also what students keep, so it explains fully. The teacher needn't read it all aloud.
        words = f", {int(s['minutes'] * level(lesson)['wpm'] * 0.8)} to {int(s['minutes'] * level(lesson)['wpm'] * 1.1)} words" if s["kind"] in ("explain", "example") else ""
        return f"## {s['title']} ({s['minutes']} min)   [{s['kind']}{words}: {s['covers']}]"

    images = research.get("images") or []
    pictures = "\n\nPICTURES YOU MAY USE (at most 2, only if one clearly shows what you describe). Write ![what it shows](P1) alone on a line:\n" + "\n".join(
        f"[{p['id']}] {p['title']}. {p['description']}" for p in images
    ) + "\n" if images else ""
    country = lesson.get("country") or "Not given. Use examples that make sense anywhere and metric units."
    if plan.get("country_note"):
        country += f" Note: {plan['country_note']} Say clearly which country any country-specific statement applies to."
    return WRITER_PROMPT.format(
        title=lesson["title"], subject=subject_of(plan, lesson), objective=lesson["objective"], audience=students(lesson), style=level(lesson)["style"],
        language=language(lesson)["name"], country=country, minutes=lesson["minutes"], earlier=earlier(lesson),
        sections="\n".join(section(s) for s in plan["sections"]) + "\nThe notes in [square brackets] are for you. Leave them out of the headings.",
        needs="\n".join(need(n) for n in plan["needs"]),
        mistake=mistake_label(lesson), ideas="\n".join(f"- {m['text']}" for m in ideas) or "- (none listed)",
        forms="\n".join(f"- {FORMS[f]}" for f in plan["forms"]),
        sources=source_pack(research, 5000), images=pictures, videos=video_pack(research),
    )


def claims_prompt(lesson: dict[str, Any], passage: str) -> str:
    return CLAIMS_PROMPT.format(
        title=lesson["title"], audience=students(lesson), language=language(lesson)["name"], passage=figures.plain(passage),
        country=f"COUNTRY: {lesson['country']}" if lesson.get("country") else "", sources=source_pack(lesson["research"] or {}, 5000),
    )


def overall_prompt(lesson: dict[str, Any]) -> str:
    return OVERALL_PROMPT.format(
        title=lesson["title"], objective=lesson["objective"], lesson=figures.plain(lesson["content"]), sources=source_pack(lesson["research"] or {}, 1500),
    )


def teaching_prompt(lesson: dict[str, Any], timing: dict[str, Any]) -> str:
    rows = [
        f"- {s['heading']}: planned {s['planned'] if s['planned'] is not None else '?'} min, "
        f"{s['words']} words, ~{s['reading']} min reading"
        + (" (optional)" if s["optional"] else "")
        for s in timing["sections"]
    ]
    rows.append(f"Total: planned {timing['planned_total']} min, estimated {timing['estimated_total']} min.")
    rows += [f"Warning: {w}" for w in timing["warnings"]]
    return TEACHING_PROMPT.format(
        title=lesson["title"],
        objective=lesson["objective"],
        audience=students(lesson),
        language=language(lesson)["name"],
        wpm=timing["wpm"],
        timing="\n".join(rows),
        lesson=figures.plain(lesson["content"]),
        issue_rules=ISSUE_RULES,
    )


def revise_prompt(content: str, issue: dict[str, Any]) -> str:
    excerpt = issue.get("excerpt") or ""
    return REVISE_PROMPT.format(
        problem=issue.get("problem", ""),
        suggestion=issue.get("suggestion", "") + (
            f"\nProposed text: {issue['fix']['text']}" if (issue.get("fix") or {}).get("text") else ""
        ),
        location=issue.get("location") or "anywhere appropriate",
        excerpt_line=f"ORIGINAL PASSAGE (may have been edited since): {json.dumps(excerpt)}" if excerpt else "",
        lesson=content,
    )
