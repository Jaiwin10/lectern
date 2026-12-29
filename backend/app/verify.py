"""Checks every factual claim in a text against its sources, section by section.

One long review tends to sample a few claims. Short passages checked in parallel
leave nowhere for an error to hide. The same check runs twice: once to correct a
draft before the teacher sees it, and once as the independent review of the result.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import checks, llm, prompts
from .config import settings
from .timing import split_sections

VERDICTS = {"supported", "well_established", "unsupported", "misleading", "incorrect"}
SOUND = {"supported", "well_established"}
SEVERITY = {"incorrect": "high", "misleading": "medium", "unsupported": "medium"}
PASSAGE_WORDS = 550


def passages(content: str) -> list[str]:
    """Whole sections, joined while short. Long sections split between paragraphs, never inside code."""
    pieces: list[str] = []
    for heading, body in split_sections(content):
        if re.match(r"watch next", heading, re.I):
            continue
        block, size = [f"## {heading}"], 0
        for part in re.split(r"(```.*?```)|\n\s*\n", body, flags=re.S):
            if not part or not part.strip():
                continue
            words = len(part.split())
            if size and size + words > PASSAGE_WORDS:
                pieces.append("\n\n".join(block))
                block, size = [f"## {heading} (continued)"], 0
            block.append(part.strip())
            size += words
        pieces.append("\n\n".join(block))
    out: list[str] = []
    for piece in pieces:
        if out and len(out[-1].split()) + len(piece.split()) <= PASSAGE_WORDS:
            out[-1] += "\n\n" + piece
        else:
            out.append(piece)
    return out


def _check(lesson: dict[str, Any], content: str, passage: str, model: str) -> list[dict[str, Any]]:
    data = llm.complete_json(prompts.FACTS_SYSTEM, prompts.claims_prompt(lesson, passage), model=model, temperature=0.1)
    out = []
    for c in data.get("claims") or []:
        if not isinstance(c, dict) or not str(c.get("claim") or "").strip():
            continue
        verdict = c.get("verdict") if c.get("verdict") in VERDICTS else "unsupported"
        span = checks.find_span(content, str(c.get("excerpt") or ""))
        out.append({
            "claim": str(c["claim"]), "verdict": verdict, "sources": [str(s) for s in c.get("sources") or []],
            "note": str(c.get("note") or ""), "excerpt": content[span[0]:span[1]] if span else "",
            "fix": str(c.get("fix") or "").strip() if verdict not in SOUND else "", "_at": span[0] if span else len(content),
        })
    return out


def claims(lesson: dict[str, Any], content: str, model: str | None = None) -> list[dict[str, Any]]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(lambda p: _check(lesson, content, p, model or settings.qc_model), passages(content)))
    found = sorted((c for g in groups for c in g), key=lambda c: c["_at"])
    return [{k: v for k, v in c.items() if k != "_at"} for c in found]


def issues(found: list[dict[str, Any]], content: str) -> list[dict[str, Any]]:
    """Every claim that isn't sound, as a recommendation the teacher can apply."""
    out = []
    for c in found:
        if c["verdict"] in SOUND:
            continue
        headings = re.findall(r"^##\s+(?!#)(.+?)\s*$", content[: max(content.find(c["excerpt"]), 0)], re.M) if c["excerpt"] else []
        out.append({
            "severity": SEVERITY[c["verdict"]], "category": "accuracy" if c["verdict"] != "unsupported" else "evidence",
            "location": headings[-1] if headings else "", "excerpt": c["excerpt"],
            "problem": f"{c['claim']} ({c['verdict']})", "suggestion": c["note"],
            "fix": {"type": "replace" if c["fix"] and c["excerpt"] else "none", "text": c["fix"]},
        })
    return out


def correct(lesson: dict[str, Any], content: str) -> tuple[str, list[dict[str, Any]]]:
    """Fix unsound claims in a fresh draft. Returns the new text and what was changed."""
    changed = []
    for c in claims(lesson, content):
        if c["verdict"] in SOUND or not c["fix"] or not c["excerpt"] or c["fix"] == c["excerpt"]:
            continue
        span = checks.find_span(content, c["excerpt"])
        # A "fix" that rewrites far more than the claim isn't a correction. Leave it for review.
        if span is None or len(c["fix"]) > 2 * len(c["excerpt"]) + 200 or re.search(r"^#{1,6}\s", c["fix"], re.M):
            continue
        content = content[: span[0]] + c["fix"] + content[span[1]:]
        changed.append(c)
    return content, changed
