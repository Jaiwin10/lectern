"""Check the time budget against the actual text.

Each `## Section (N min)` heading is the planned time. We then estimate how long
the section really takes:
  - prose at the reading pace of the lesson's level (130 words a minute for
    undergraduates, slower for younger students),
  - code at 8 seconds per line,
  - plus half a minute to work through each code block, table, equation or picture,
  - plus time for questions and pauses while a teacher explains: up to 36 seconds for each minute
    of reading, if the section has the room. Without it, every minute would have to be filled with
    words, and lessons came out as walls of text.
Activities, discussions and checks take their planned time, because students are
working rather than reading. The estimate is compared with the budget both ways.

Section kinds come from the topic plan when there is one, so this works in any
language. Lessons without a plan fall back to English heading words.
"""

from __future__ import annotations

import re
from typing import Any

from . import locale_data
from .scripts import count_words

WPM = 130
SECONDS_PER_CODE_LINE = 8
TALKED_KINDS = {"hook", "recap"}  # mostly the class talking, so they take their planned time and are never padded
MINUTES_PER_BLOCK = 0.5
TALK = 0.6  # questions and pauses, as a share of the reading time
TARGET = 45
SLACK = 0.11  # 45 minutes may measure 40 to 50
ACTIVE_KINDS = {"refresher", "practice", "activity", "discussion", "check"}

H2 = re.compile(r"^##\s+(?!#)(.+?)\s*$", re.M)
# "(10 min)" is what the writer is asked for. Other brackets and words for minutes turn up too.
MINUTES = re.compile(r"[(（]\s*(\d+(?:\.\d+)?)\s*(?:[-–]\s*(\d+(?:\.\d+)?)\s*)?(?:min(?:ute)?s?|分钟|分|मिनट|دقيقة|دقائق)\s*[)）]", re.I)
OPTIONAL = re.compile(r"optional|not counted|after (the )?lesson|^watch|video|further reading|references", re.I)
ACTIVE = re.compile(r"activity|exercise|^practice|try it|hands[- ]on|knowledge check|quiz|check your|discussion|\blab\b", re.I)
CODE_BLOCK = re.compile(r"```.*?```", re.S)


def split_sections(markdown: str) -> list[tuple[str, str]]:
    """Return (heading, body) for each H2 section; text before the first H2 is 'Introduction'."""
    matches = list(H2.finditer(markdown))
    sections: list[tuple[str, str]] = []
    head = markdown[: matches[0].start()] if matches else markdown
    head = re.sub(r"^#\s+.*$", "", head, count=1, flags=re.M)
    if head.strip():
        sections.append(("Introduction", head))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        sections.append((m.group(1), markdown[m.end() : end]))
    return sections


def prose_words(text: str) -> int:
    text = CODE_BLOCK.sub(" ", text)
    text = re.sub(r"\[(?:[SBV]\d+(?:,\s*)?)+\]", " ", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"\$\$.+?\$\$", " ", text, flags=re.S)
    return count_words(text)


def blocks(text: str) -> int:
    """Code blocks and tables, each of which takes a moment to work through."""
    tables = len(re.findall(r"^\s*\|?\s*:?-{3,}", text, re.M))
    equations = len(re.findall(r"\$\$.+?\$\$", text, re.S))
    pictures = len(re.findall(r"!\[[^\]]*\]\(", text))
    return len(CODE_BLOCK.findall(text)) + tables + equations + pictures


def code_lines(text: str) -> int:
    total = 0
    for block in CODE_BLOCK.findall(text):
        lines = [ln for ln in block.splitlines()[1:-1] if ln.strip()]
        total += len(lines)
    return total


def bare(heading: str) -> str:
    """A heading without its minutes, as the plan stores it."""
    return MINUTES.sub("", heading).strip(" -–:")


def kinds_from(plan: dict[str, Any] | None) -> dict[str, str]:
    return {bare(s["title"]).casefold(): s["kind"] for s in (plan or {}).get("sections", [])}


def estimate(markdown: str, minutes: int = TARGET, plan: dict[str, Any] | None = None, wpm: int = WPM) -> dict[str, Any]:
    sections: list[dict[str, Any]] = []
    kinds = kinds_from(plan)
    low, high = minutes * (1 - SLACK), minutes * (1 + SLACK)
    for heading, body in split_sections(markdown):
        m = MINUTES.search(heading)
        planned = float(m.group(2) or m.group(1)) if m else None
        words = prose_words(body)
        code = code_lines(body)
        reading = words / wpm + code * SECONDS_PER_CODE_LINE / 60 + blocks(body) * MINUTES_PER_BLOCK
        kind = kinds.get(bare(heading).casefold())
        active = kind in ACTIVE_KINDS | TALKED_KINDS if kind else bool(ACTIVE.search(heading))
        # Talk fills a section up to its planned time and never pushes it over.
        talk = max(0.0, min(reading * TALK, (planned or 0) - reading))
        estimated = max(reading, planned or 0) if active else reading + talk
        sections.append({
            "heading": bare(heading),
            "planned": planned,
            "words": words,
            "code_lines": code,
            "reading": round(reading, 1),
            "estimated": round(estimated, 1),
            "kind": "activity" if active else "reading",
            "optional": kind == "watch" if kind else bool(OPTIONAL.search(heading)),
        })

    counted = [s for s in sections if not s["optional"]]
    planned_total = sum(s["planned"] or 0 for s in counted)
    estimated_total = sum(s["estimated"] for s in counted)
    warnings = []
    if planned_total and abs(planned_total - minutes) > 1:
        warnings.append(f"The planned section times add up to {planned_total:g} min, not {minutes}.")
    if not planned_total:
        warnings.append("No section has a planned time. Add '(N min)' to each ## heading.")
    for s in counted:
        if s["planned"] and s["reading"] > s["planned"] * 1.25 + 1:
            warnings.append(
                f"“{s['heading']}” needs about {s['reading']:.0f} min to read but is planned for {s['planned']:g} min."
            )
        elif s["planned"] and s["kind"] == "reading" and s["planned"] >= 5 and s["estimated"] < s["planned"] * 0.5:
            warnings.append(
                f"“{s['heading']}” is planned for {s['planned']:g} min but has only about {s['estimated']:.0f} min of material."
            )
    if estimated_total > high:
        warnings.append(f"Estimated total is {estimated_total:.0f} min, over the {minutes}-minute budget.")
    elif estimated_total < low:
        warnings.append(
            f"Estimated total is {estimated_total:.0f} min, so the lesson will likely finish early. Add depth or practice."
        )
    fits = low <= estimated_total <= high and abs(planned_total - minutes) <= 1
    return {
        "sections": sections,
        "planned_total": round(planned_total, 1),
        "estimated_total": round(estimated_total, 1),
        "words": sum(s["words"] for s in sections),
        "wpm": wpm,
        "target": minutes,
        "fits": fits,
        "warnings": warnings,
    }


def of(lesson: dict[str, Any], content: str | None = None) -> dict[str, Any]:
    """Time a lesson with its own length, plan and level."""
    pace = locale_data.level(lesson)["wpm"] if lesson.get("level") else WPM
    return estimate(lesson["content"] if content is None else content, lesson.get("minutes") or TARGET, lesson.get("plan"), pace)
