"""Checks every factual claim in a text against its sources, section by section.

One long review tends to sample a few claims. Short passages checked in parallel
leave nowhere for an error to hide. The check corrects a draft before the teacher sees
it, then reviews the result. Passages that didn't change in between keep their answer.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import arithmetic, checks, llm, prompts
from .config import settings
from .research import keywords
from .scripts import count_words, has_han
from .timing import split_sections

VERDICTS = {"supported", "well_established", "unsupported", "misleading", "incorrect"}
SOUND = {"supported", "well_established"}
SEVERITY = {"incorrect": "high", "misleading": "medium", "unsupported": "medium"}
PASSAGE_WORDS = 550
REASON = True  # chosen by measurement, see docs/EVALUATION.md


def _words(text: str) -> int:
    """Chinese has no spaces to count. Everything else is split exactly as in the benchmark (docs/EVALUATION.md)."""
    return count_words(text) if has_han(text) else len(text.split())


def passages(content: str) -> list[str]:
    """Whole sections, joined while short. Long sections split between paragraphs, never inside code."""
    pieces: list[str] = []
    for heading, body in split_sections(content):
        lines = [line for line in body.split("\n") if line.strip()]
        # A list of videos, whatever its heading is called in this language, holds nothing the sources could confirm.
        if re.match(r"watch next", heading, re.I) or lines and all(re.match(r"\s*[-*+]\s.*\]\(https://(?:www\.)?youtu", line) for line in lines):
            continue
        block, size = [f"## {heading}"], 0
        for part in re.split(r"(```.*?```)|\n\s*\n", body, flags=re.S):
            if not part or not part.strip():
                continue
            words = _words(part)
            if size and size + words > PASSAGE_WORDS:
                pieces.append("\n\n".join(block))
                block, size = [f"## {heading} (continued)"], 0
            block.append(part.strip())
            size += words
        pieces.append("\n\n".join(block))
    out: list[str] = []
    for piece in pieces:
        if out and _words(out[-1]) + _words(piece) <= PASSAGE_WORDS:
            out[-1] += "\n\n" + piece
        else:
            out.append(piece)
    return out


def relevant(research: dict[str, Any], passage: str, most: int = 6) -> dict[str, Any]:
    """The sources a passage cites, then those that share the most words with it."""
    cited, words = set(checks.cited_ids(passage)), set(keywords(passage))

    def closeness(source: dict[str, Any]) -> float:
        own = set(keywords(source.get("content") or source.get("description") or ""))
        return len(words & own) / (len(own) ** 0.5 + 1)

    pool = research.get("web", []) + research.get("books", [])
    ranked = sorted(pool, key=lambda s: (s["id"] not in cited, -closeness(s)))
    keep = {s["id"] for s in ranked[: max(most, sum(s["id"] in cited for s in pool))]}
    return {kind: [s for s in research.get(kind, []) if s["id"] in keep] for kind in ("web", "books")}


def without_citations(text: str, ids: set[str]) -> str:
    """Take out citations with the comma or space that belonged to them, and keep the others apart from the word before."""
    one = r"\[(?:" + "|".join(map(re.escape, sorted(ids))) + r")\]"
    text = re.sub(rf"(?<=\])\s*[,;]\s*{one}|\s*{one}\s*[,;](?=\s*\[)|\s*{one}", "", text)
    return re.sub(r"(?<=[^\s\[\](])(?=\[[SBV]\d+\])", " ", text)


def _check(lesson: dict[str, Any], content: str, passage: str, model: str) -> list[dict[str, Any]]:
    focused = {**lesson, "research": relevant(lesson["research"] or {}, passage)}
    data = llm.complete_json(prompts.FACTS_SYSTEM, prompts.claims_prompt(focused, passage), model=model, temperature=0.1, reason=REASON, list_key="claims", remember=True)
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
        # A true sentence with a wrong citation keeps its words and loses the citation.
        wrong = {str(i) for i in c.get("wrong_citations") or []} & set(checks.cited_ids(out[-1]["excerpt"]))
        if verdict in SOUND and wrong:
            out[-1].update(
                wrong_citations=sorted(wrong), note=f"True, but {', '.join(sorted(wrong))} doesn't say it.",
                fix=without_citations(out[-1]["excerpt"], wrong),
            )
    return out


def _sums(content: str) -> list[dict[str, Any]]:
    out = []
    for s in arithmetic.wrong_sums(content):
        text = content[s["start"]:s["end"]]
        at = text.rfind(s["written"])
        out.append({
            "claim": s["text"], "verdict": "incorrect", "sources": [], "excerpt": text,
            "note": f"This works out to {s['value']}, not {s['written'] or 'what is written'}. Checked by calculation.",
            "fix": f"{text[:at]}{s['value']}{text[at + len(s['written']):]}" if s["written"] and text.count("=") == 1 else "", "_at": s["start"],
        })
    return out


def claims(lesson: dict[str, Any], content: str, model: str | None = None) -> list[dict[str, Any]]:
    with ThreadPoolExecutor(max_workers=3) as pool:
        groups = list(pool.map(lambda p: _check(lesson, content, p, model or settings.qc_model), passages(content)))
    found = [c for g in groups for c in g] + _sums(content)
    found.sort(key=lambda c: c["_at"])
    return [{k: v for k, v in c.items() if k != "_at"} for c in found]


def issues(found: list[dict[str, Any]], content: str) -> list[dict[str, Any]]:
    """Every claim that isn't sound, and every wrong citation, as a recommendation the teacher can apply."""
    out = []
    for c in found:
        miscited = bool(c.get("wrong_citations"))
        if c["verdict"] in SOUND and not miscited:
            continue
        headings = re.findall(r"^##\s+(?!#)(.+?)\s*$", content[: max(content.find(c["excerpt"]), 0)], re.M) if c["excerpt"] else []
        out.append({
            "severity": "low" if miscited else SEVERITY[c["verdict"]],
            "category": "citation" if miscited else "evidence" if c["verdict"] == "unsupported" else "accuracy",
            "location": headings[-1] if headings else "", "excerpt": c["excerpt"],
            "problem": f"{c['claim']} ({'wrong citation' if miscited else c['verdict']})", "suggestion": c["note"],
            "fix": {"type": "replace" if c["fix"] and c["excerpt"] else "none", "text": c["fix"]},
        })
    return out


def correct(lesson: dict[str, Any], content: str) -> tuple[str, list[dict[str, Any]]]:
    """Fix wrong or misleading claims and remove wrong citations in a fresh draft.

    A claim that is only unproven is left for the teacher: rewriting it tends to replace something
    true with something vague. Returns the new text and what was changed.
    """
    changed = []
    for c in claims(lesson, content):
        if c["verdict"] == "unsupported" or not c["fix"] or not c["excerpt"] or c["fix"] == c["excerpt"]:
            continue
        span = checks.find_span(content, c["excerpt"])
        # A "fix" that rewrites far more than the claim isn't a correction. Leave it for review.
        if span is None or len(c["fix"]) > 2 * len(c["excerpt"]) + 200 or re.search(r"^#{1,6}\s", c["fix"], re.M):
            continue
        content = content[: span[0]] + c["fix"] + content[span[1]:]
        changed.append(c)
    return content, changed
