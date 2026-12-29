"""The fact checker Lectern shipped with first: one call that samples 10 to 15 claims. Kept only for comparison."""

from __future__ import annotations

from typing import Any

from app import llm
from app.prompts import source_pack

FACTS_SYSTEM = """You are a meticulous technical fact-checker. You did not write this lesson and you
have no stake in it. Be skeptical: a claim is "supported" only if a provided source excerpt
actually says it. You judge facts and sources only, not teaching style."""

ISSUE_RULES = """For each issue, "excerpt" MUST be copied character-for-character from the lesson
(one sentence up to one short paragraph, keep the Markdown and any [S#] tags exactly), because
the tool finds it by exact match. Write the "fix" so it can be applied without further editing:
- "replace": "text" is a drop-in replacement for the excerpt, in the same Markdown style.
- "insert_after": "text" is new Markdown to insert after the excerpt (excerpt = the anchor).
- "none": only when the problem cannot be fixed by a local edit; then "text" is "".
Keep fixes small and specific. Never invent sources; reuse existing [S#] IDs where they apply."""

FACTS_PROMPT = """Audit the lesson below for factual accuracy and source quality.

LESSON TITLE: {title}
LEARNING OBJECTIVE: {objective}

SOURCES THE LESSON WAS WRITTEN FROM:
{sources}

LESSON:
<<<LESSON
{lesson}
LESSON>>>

Do the following:
1. CLAIMS. Pick the 10 to 15 most important factual claims MADE IN THE LESSON (definitions,
   rules, numbers, behaviour, comparisons, and the answers in the answer key). Only judge
   statements that appear in the lesson text; never list a fact that appears only in the
   sources. Judge each claim exactly as worded, including qualifiers such as "always",
   "never", "hidden", "secure" or "only": a claim that is right in spirit but wrong as worded
   is "misleading". Give each a verdict:
   - "supported": a source excerpt above states it (list the IDs).
   - "well_established": no excerpt states it, but it is standard, correct knowledge in the field
     exactly as worded.
   - "unsupported": you cannot confirm it from the sources and it is not standard knowledge.
   - "misleading": technically true but likely to give learners the wrong idea.
   - "incorrect": wrong. Give the correct statement in "note".
   Also flag a cited claim whose cited source does not say it (citation mismatch) as "unsupported".
2. SOURCES. For each source ID, rate relevance (high/medium/low) and reliability
   (high/medium/low) with a short reason (publisher, how authoritative it is, how current).
3. GAPS. List inconsistencies inside the lesson, outdated statements, over-generalisations,
   and important facts the objective needs that the lesson leaves out or gets vague about.
4. ISSUES. Turn every problem into an issue with a ready-to-apply fix.
{issue_rules}

Return JSON only, exactly in this shape:
{{
  "summary": "2-3 sentences: overall factual reliability and the most important problems",
  "claims": [{{"claim": "...", "verdict": "supported|well_established|unsupported|misleading|incorrect", "sources": ["S1"], "note": "..."}}],
  "source_review": [{{"source_id": "S1", "relevance": "high|medium|low", "reliability": "high|medium|low", "note": "..."}}],
  "gaps": ["..."],
  "issues": [{{"severity": "high|medium|low", "category": "accuracy|citation|source|gap|consistency", "location": "section heading", "excerpt": "...", "problem": "...", "suggestion": "...", "fix": {{"type": "replace|insert_after|none", "text": "..."}}}}]
}}"""


def check(lesson: dict[str, Any], content: str, model: str) -> list[str]:
    """Passages this checker says are wrong or unsupported."""
    data = llm.complete_json(FACTS_SYSTEM, FACTS_PROMPT.format(
        title=lesson["title"], objective=lesson["objective"], sources=source_pack(lesson["research"], 3500), lesson=content, issue_rules=ISSUE_RULES,
    ), model=model, temperature=0.1)
    return [str(i.get("excerpt") or "") for i in data.get("issues") or [] if isinstance(i, dict) and i.get("category") != "gap"]
