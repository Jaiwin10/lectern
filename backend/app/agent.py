"""The research agent. It works from the plan's evidence questions, not from keywords.

  1. Search every source for each question.
  2. A model judges which sources really answer which question.
  3. Search again, with new queries, only for questions that still lack evidence.
It stops when everything is covered or after three rounds. Each step is recorded in
`trace`, so the teacher can see how the evidence was found.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

import httpx

from . import jobs, llm, openstax, plan_prompts, providers, research
from .config import settings
from .sources import domain_of, rate

log = logging.getLogger("lectern.agent")

MAX_ROUNDS = 3
MAX_SOURCES = 14
MAX_CANDIDATES = 48
SOURCE_CHARS = 5000
ENOUGH = 3  # reliable sources needed when the teacher uploaded nothing
RELIABLE = {"high", "good"}
STATUSES = ("full", "partial", "none")


class ThinEvidence(jobs.JobError):
    """Too little reliable evidence to write from. The research found so far is attached."""

    def __init__(self, found: dict[str, Any], reliable: int):
        gaps = [c["question"] for c in found["coverage"] if c["status"] == "none"]
        why = (
            f"Only {reliable} reliable source(s) were found for this topic." if reliable < ENOUGH
            else f"No good source was found for {len(gaps)} of the {len(found['coverage'])} questions this lesson depends on, such as “{gaps[0]}”"
        )
        super().__init__(
            f"{why} Add your own material, make the title or objective more specific, or choose to continue with a warning on the lesson."
        )
        self.found = found


def _tools(lesson: dict[str, Any], plan: dict[str, Any]) -> dict[str, Callable[[str], list[dict[str, Any]]]]:
    lang = lesson.get("language") or "en"
    tools: dict[str, Callable[[str], list[dict[str, Any]]]] = {}
    if lesson.get("document_ids"):
        tools["Your material"] = lambda q: providers.uploads(q, lesson["document_ids"])
    if plan.get("textbooks"):
        # The books are in English, so a lesson in another language searches them with its English query.
        english = {} if lang == "en" else {n["queries"][0]: n["queries"][-1] for n in plan["needs"]}
        tools["OpenStax"] = lambda q: openstax.search(q, plan["textbooks"], english.get(q, ""))
    if settings.tavily_api_key:
        tools["Tavily"] = lambda q: providers.tavily(q, lang)
    if "code" in plan["forms"]:
        tools["MDN Web Docs"] = lambda q: providers.mdn(q, lang)
    tools["Wikipedia"] = lambda q: providers.wikipedia(q, lang)
    tools["OpenAlex"] = lambda q: providers.openalex(q, lang)
    return tools


class _Evidence:
    """Every page found, merged by address, with the questions it was found for."""

    def __init__(self) -> None:
        self.pages: dict[str, dict[str, Any]] = {}

    def add(self, need: dict[str, Any], query: str, page: dict[str, Any]) -> bool:
        known = self.pages.get(page["url"])
        if known:
            known["found_for"].add(need["id"])
            return False
        if len(self.pages) >= MAX_CANDIDATES or len(page["text"]) < 150:
            return False
        rating = page.get("rating") or rate(page["url"])
        self.pages[page["url"]] = {**page, "rating": rating, "key": f"K{len(self.pages) + 1}", "query": query, "found_for": {need["id"]}}
        return True

    def excerpt(self, page: dict[str, Any], needs: list[dict[str, Any]], limit: int) -> str:
        """The parts that bear on the questions this page was found for."""
        questions = [" ".join(research.keywords(n["question"] + " " + " ".join(n["queries"]))) for n in needs if n["id"] in page["found_for"]]
        text = research.select_relevant(page["text"], questions, limit)
        return (text or page["text"])[:limit]


def _search(tools: dict, wanted: list[tuple[dict, str]], evidence: _Evidence, notes: list[str]) -> dict[str, int]:
    """Run each source in its own thread, one query at a time within a source."""
    def run(item: tuple[str, Callable]) -> tuple[str, list, list[str]]:
        name, tool = item
        found, failures = [], 0
        for need, query in wanted:
            try:
                found += [(need, query, p) for p in tool(query)]
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                failures += 1
                log.warning("%s failed for %r: %s", name, query, exc)
                if failures == 2:  # it's down or refusing us, so stop asking
                    break
        return name, found, [f"{name} didn't answer every search, so some of its pages may be missing."] if failures else []

    new = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, found, problems in pool.map(run, tools.items()):
            new[name] = sum(evidence.add(need, query, page) for need, query, page in found)
            notes += [p for p in problems if p not in notes]
    return new


def _judge(lesson: dict[str, Any], plan: dict[str, Any], needs: list[dict[str, Any]], evidence: _Evidence) -> dict[str, dict[str, Any]]:
    pages = list(evidence.pages.values())
    data = llm.complete_json(
        plan_prompts.RESEARCHER_SYSTEM,
        plan_prompts.judge_prompt(lesson, plan, needs, [(p["key"], p["title"], p["rating"]["label"], evidence.excerpt(p, needs, 1400)) for p in pages]),
        model=settings.qc_model, temperature=0.1,
    )
    keys = {p["key"] for p in pages}
    said = {str(r.get("id")): r for r in data.get("needs") or [] if isinstance(r, dict)}
    out = {}
    for n in needs:
        r = said.get(n["id"], {})
        chosen = [str(k) for k in r.get("sources") or [] if str(k) in keys]
        status = r.get("status") if r.get("status") in STATUSES and chosen else "none"
        out[n["id"]] = {
            "status": status, "sources": chosen, "missing": str(r.get("missing") or "")[:200],
            "queries": [str(q).strip()[:120] for q in r.get("queries") or [] if str(q).strip()][:2],
        }
    return out


def run(lesson: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    needs, evidence = plan["needs"], _Evidence()
    tools = _tools(lesson, plan)
    notes: list[str] = []
    trace: list[dict[str, Any]] = []
    asked: list[str] = []
    wanted = [(n, n["queries"][0]) for n in needs]
    verdicts: dict[str, dict[str, Any]] = {}
    for round_no in range(1, MAX_ROUNDS + 1):
        asked += [q for _, q in wanted]
        new = _search(tools, wanted, evidence, notes)
        trace.append({"round": round_no, "queries": [q for _, q in wanted], "found": new})
        if not evidence.pages:
            if round_no == 1 and len(notes) >= len(tools):
                raise research.ResearchError("No source could be reached. Check your connection and retry.")
            break
        verdicts = _judge(lesson, plan, needs, evidence)
        gaps = [n for n in needs if verdicts[n["id"]]["status"] != "full"]
        trace[-1].update(covered=len(needs) - len(gaps), questions=len(needs), missing=[verdicts[n["id"]]["missing"] or n["question"] for n in gaps])
        # The judge knows what is missing, so its searches come first. The plan's spare ones are the backup.
        wanted = []
        for n in gaps:
            fresh = [q for q in verdicts[n["id"]]["queries"] + n["queries"] if q not in asked]
            wanted += [(n, q) for q in fresh[:1 if verdicts[n["id"]]["status"] == "partial" else 2]]
        if not wanted:
            break
    return _result(lesson, plan, evidence, verdicts, notes, trace, asked, tools)


def _extra(name: str, nothing: Any, notes: list[str], find: Callable[..., Any], *args: Any) -> Any:
    """Books, videos and pictures are a bonus. Whatever goes wrong there, the lesson goes on without them."""
    try:
        return find(*args)
    except Exception:
        log.exception("%s couldn't be searched", name)
        notes.append(f"{name} couldn't be searched.")
        return nothing


def _result(lesson, plan, evidence, verdicts, notes, trace, asked, tools) -> dict[str, Any]:
    needs = plan["needs"]
    used: dict[str, list[str]] = {}
    for n in needs:
        for key in verdicts.get(n["id"], {}).get("sources", []):
            used.setdefault(key, []).append(n["id"])
    pages = {p["key"]: p for p in evidence.pages.values()}
    # Each question keeps its best source, then the most useful and most reliable fill the rest.
    ranked = sorted(used, key=lambda k: (pages[k]["rating"]["rank"], -len(used[k])))
    first = [next(k for k in ranked if n["id"] in used[k]) for n in needs if any(n["id"] in v for v in used.values())]
    chosen = list(dict.fromkeys(first + ranked))[:MAX_SOURCES]
    chosen.sort(key=lambda k: (pages[k]["rating"]["rank"], -len(used[k])))

    web = []
    for i, key in enumerate(chosen, 1):
        p = pages[key]
        web.append({
            "id": f"S{i}", "kind": "upload" if p["provider"] == "Your material" else "web", "title": p["title"], "url": p["url"],
            "domain": "Your material" if p["provider"] == "Your material" else domain_of(p["url"]),
            "tier": p["rating"]["tier"], "tier_label": p["rating"]["label"], "content": evidence.excerpt(p, needs, SOURCE_CHARS),
            "provider": p["provider"], "query": p["query"], "needs": used[key],
        })
    ids = {key: f"S{i}" for i, key in enumerate(chosen, 1)}
    coverage = []
    for n in needs:
        v = verdicts.get(n["id"], {"status": "none", "sources": [], "missing": ""})
        kept = [ids[k] for k in v["sources"] if k in ids]
        coverage.append({"id": n["id"], "question": n["question"], "status": v["status"] if kept else "none", "sources": kept, "missing": v["missing"]})

    lang = lesson.get("language") or "en"
    topic = lesson["title"] if lang != "en" else plan.get("topic_english") or lesson["title"]  # "normalization" alone finds other subjects
    with ThreadPoolExecutor(max_workers=3) as pool:  # none of them needs another
        books_found = pool.submit(_extra, "Books", ([], "none"), notes, research.find_books, topic, notes, lang)
        videos_found = pool.submit(_extra, "Videos", [], notes, research.find_videos, topic, lesson["objective"], notes, lang)
        seen = plan.get("picture_query") or plan.get("topic_english") or lesson["title"]
        images = _extra("Pictures", [], notes, providers.pictures, seen) if "picture" in plan["forms"] else []
        (books, book_source), videos = books_found.result(), videos_found.result()
    reliable = sum(1 for s in web if s["tier"] in RELIABLE)
    uncovered = sum(1 for c in coverage if c["status"] == "none")
    # Many sources that miss the point are as risky as too few.
    thin = (reliable < ENOUGH and not any(s["kind"] == "upload" for s in web)) or uncovered * 3 > len(needs)
    found = {
        "queries": list(dict.fromkeys(asked)), "web": web,
        "books": [{"id": f"B{i}", "kind": "book", **b} for i, b in enumerate(books, 1)],
        "videos": [{"id": f"V{i}", "kind": "video", **v} for i, v in enumerate(videos, 1)],
        "images": images, "notes": notes,
        "providers": {"web": ", ".join(t for t in tools if any(s["provider"] == t for s in web)) or "none", "books": book_source, "videos": videos[0]["provider"] if videos else "none"},
        "coverage": coverage, "trace": trace, "thin": thin, "collected_at": time.time(),
    }
    if not web or (thin and not plan.get("accept_thin")):
        raise ThinEvidence(found, reliable)
    return found
