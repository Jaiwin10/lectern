"""Where evidence comes from. Each function takes a query and returns pages with their text.

A page is {title, url, text, provider} plus an optional fixed rating. Ratings come from
`sources.py` or the kind of source, never from an AI model.
"""

from __future__ import annotations

import re
import time
from typing import Any

import httpx
import mwparserfromhell

from . import pace, research
from .config import settings
from .documents import search as search_documents
from .research import UA, _html_text, keywords
from .sources import RESEARCH, UPLOAD

Page = dict[str, Any]
TRIES = 4


def _get(url: str, params: dict[str, Any], timeout: float = 20, turn: tuple[str, float] | None = None) -> Any:
    """GET with polite retries when a service asks us to slow down."""
    for attempt in range(TRIES):
        if turn:
            pace.wait_turn(*turn)
        resp = httpx.get(url, params=params, headers=UA, timeout=timeout, follow_redirects=True)
        if resp.status_code not in (429, 503) or attempt == TRIES - 1:
            break
        wait = resp.headers.get("retry-after", "")
        time.sleep(min(float(wait) if wait.isdigit() else 2.0, 8.0) + 2 * attempt)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------- Wikimedia

def _wiki_api(host: str, params: dict[str, Any]) -> dict[str, Any]:
    return _get(f"https://{host}/w/api.php", {**params, "format": "json", "formatversion": 2, "maxlag": 5}, turn=("wikimedia", 1.5))


def _plain(wikitext: str) -> str:
    """Readable text from wiki markup, keeping headings, paragraphs and formulas."""
    code = mwparserfromhell.parse(re.sub(r"<!--.*?-->", "", wikitext, flags=re.S))
    for node in code.filter_tags(matches=lambda t: str(t.tag).lower() in ("ref", "table", "gallery", "timeline")):
        _drop(code, node)
    for node in code.filter_tags(matches=lambda t: str(t.tag).lower() == "math"):
        _drop(code, node, f"${' '.join(str(node.contents).split())}$")
    for link in code.filter_wikilinks():
        if re.match(r"\s*:?[^|\]]{2,20}:", str(link.title)):  # files, images and categories, in any language
            _drop(code, link)
    text = code.strip_code(normalize=True, collapse=True)
    text = re.split(r"\n\s*(?:See also|References|External links|Further reading|Notes|Véase también|Referencias|Voir aussi|Références|Siehe auch|Einzelnachweise)\s*\n", text)[0]
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _drop(code: Any, node: Any, instead: str = "") -> None:
    try:
        code.replace(node, instead)
    except ValueError:  # already gone, inside something else that was removed
        pass


def wikipedia(query: str, lang: str = "en") -> list[Page]:
    """The three best articles, found and read in a single request."""
    data = _wiki_api(f"{lang}.wikipedia.org", {
        "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 3, "gsrnamespace": 0,
        "prop": "revisions|info", "inprop": "url", "rvprop": "content", "rvslots": "main",
    })
    pages = []
    for page in sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        raw = ((page.get("revisions") or [{}])[0].get("slots", {}).get("main", {})).get("content") or ""
        text = _plain(raw[:200_000])
        if len(text) > 300 and "may refer to:" not in text[:400]:
            pages.append({
                "title": f"{page['title']} (Wikipedia)", "url": page.get("canonicalurl") or page["fullurl"],
                "text": text, "provider": "Wikipedia",
            })
    return pages


def pictures(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Openly licensed pictures from Wikimedia Commons, with the credit their licences require."""
    data = _wiki_api("commons.wikimedia.org", {
        "action": "query", "generator": "search", "gsrsearch": f"{query} filetype:bitmap|drawing", "gsrnamespace": 6, "gsrlimit": 12,
        "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 900,
    })
    out = []
    for page in sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = {k: _html_text(str(v.get("value", ""))) for k, v in (info.get("extmetadata") or {}).items()}
        licence = meta.get("LicenseShortName", "")
        if not licence.lower().startswith(("cc", "public domain", "pd")) or "nc" in licence.lower().split("-") or not info.get("thumburl"):
            continue
        if info.get("width", 0) < 400:
            continue
        out.append({
            "id": f"P{len(out) + 1}", "title": page["title"].removeprefix("File:").rsplit(".", 1)[0].replace("_", " "),
            "description": meta.get("ImageDescription", "")[:300], "image": info["thumburl"], "url": info["descriptionurl"],
            "author": " ".join(meta.get("Artist", "Unknown").split())[:80] or "Unknown", "licence": licence,
        })
        if len(out) == limit:
            break
    return out


# ---------------------------------------------------------------- published research

def _abstract(index: dict[str, list[int]] | None) -> str:
    """OpenAlex stores abstracts as word positions. Put the words back in order."""
    placed = sorted((i, word) for word, places in (index or {}).items() for i in places)
    return " ".join(word for _, word in placed)


def openalex(query: str, lang: str = "en") -> list[Page]:
    params: dict[str, Any] = {
        "search": query, "per-page": 4,
        # Retracted papers are never used.
        "filter": f"has_abstract:true,is_retracted:false,language:{'|'.join(dict.fromkeys((lang, 'en')))}",
        "select": "id,title,doi,publication_year,cited_by_count,primary_location,abstract_inverted_index",
    }
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    pages = []
    for w in _get("https://api.openalex.org/works", params).get("results", []):
        text = _abstract(w.get("abstract_inverted_index"))
        if len(text) < 300 or not w.get("title"):
            continue
        journal = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "journal"
        pages.append({
            "title": f"{_html_text(w['title'])} ({journal}, {w.get('publication_year')})", "url": w.get("doi") or w["id"],
            "text": text, "provider": "OpenAlex", "rating": RESEARCH,
        })
    return pages


def eric(topic: str, limit: int = 6) -> list[Page]:
    """Education research on what students get wrong about a topic (US Institute of Education Sciences)."""
    words = " AND ".join(keywords(topic)[:4]) or topic
    data = _get("https://api.ies.ed.gov/eric/", {
        "search": f"({words}) AND (misconceptions OR misconception OR \"alternative conceptions\" OR \"common errors\")",
        "format": "json", "rows": limit, "fields": "id,title,description,publicationdateyear",
    })
    return [
        {
            "title": f"{d['title'].rstrip('.')} (ERIC, {d.get('publicationdateyear', 'n.d.')})", "url": f"https://eric.ed.gov/?id={d['id']}",
            "text": d["description"], "provider": "ERIC", "rating": RESEARCH,
        }
        for d in data.get("response", {}).get("docs", []) if len(d.get("description") or "") > 200
    ]


# ---------------------------------------------------------------- the open web and the teacher's files

def mdn(query: str, _: str = "en") -> list[Page]:
    terms = keywords(query)
    return [
        {"title": p["title"], "url": p["url"], "text": p["content"], "provider": p["provider"]}
        for p in research._web_mdn([query], terms, terms)[:2]
    ]


def tavily(query: str, _: str = "en") -> list[Page]:
    return [
        {"title": r.get("title") or r["url"], "url": r["url"], "text": (r.get("content") or "").strip(), "provider": "Tavily"}
        for r in research._tavily(query, max_results=5) if r.get("url") and "youtube.com" not in r["url"]
    ]


def uploads(query: str, document_ids: list[str]) -> list[Page]:
    return [
        {
            "title": f"{h['title']}, page {h['page']}", "url": f"/api/documents/{h['document_id']}/pages/{h['page']}",
            "text": h["text"], "provider": "Your material", "rating": UPLOAD,
        }
        for h in search_documents(document_ids, query, 3)
    ]
