"""Peer-reviewed university textbooks from OpenStax, searched one book at a time.

The plan names the books that teach the topic in the teacher's subject, so "normalization" in a
database lesson never reads a statistics chapter. The text is used as evidence and credited with a
link, never copied into a lesson.
"""

from __future__ import annotations

import re
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
from lxml import html

from .research import UA, keywords

SITE = "https://openstax.org"
DAY = 24 * 3600
MOST_BOOKS = 3
PAGES_A_BOOK = 2
KEPT = 60  # chapters kept in memory, so one lesson's questions don't fetch the same one again
TEXTBOOK = {"tier": "high", "rank": 0, "label": "Peer-reviewed textbook"}

# slug: (id, title). The newest edition of each, from OpenStax's own list.
BOOKS: dict[str, tuple[str, str]] = {
    "algebra-and-trigonometry-2e": ("eaefdaf1-bda0-4ada-a9fe-f1c065bfcc4e", "Algebra and Trigonometry 2e"),
    "american-government-4e": ("cf61aefd-61e9-4bee-8340-db083e1898d9", "American Government 4e"),
    "anatomy-and-physiology-2e": ("4fd99458-6fdf-49bc-8688-a6dc17a1268d", "Anatomy and Physiology 2e"),
    "astronomy-2e": ("4c29f9e5-a53d-42c0-bdb5-091990527d79", "Astronomy 2e"),
    "biology-2e": ("8d50a0af-948b-4204-a71d-4826cba765b8", "Biology 2e"),
    "business-ethics": ("914ac66e-e1ec-486d-8a9c-97b0f7a99774", "Business Ethics"),
    "business-law-i-essentials-2e": ("1e22d1f5-bfd0-4e4e-bbb1-71452f363d19", "Business Law I Essentials 2e"),
    "calculus-volume-1": ("8b89d172-2927-466f-8661-01abc7ccdba4", "Calculus Volume 1"),
    "calculus-volume-2": ("1d39a348-071f-4537-85b6-c98912458c3c", "Calculus Volume 2"),
    "calculus-volume-3": ("a31cd793-2162-4e9e-acb5-6e6bbd76a5fa", "Calculus Volume 3"),
    "chemistry-2e": ("7fccc9cf-9b71-44f6-800b-f9457fd64335", "Chemistry 2e"),
    "clinical-nursing-skills": ("75dc0490-e1d0-4c96-b05a-d59274e287cc", "Clinical Nursing Skills"),
    "college-algebra-2e": ("35d7cce2-48dd-4403-b6a5-e828cb5a17da", "College Algebra 2e"),
    "college-physics-2e": ("a31df062-930a-4f46-8953-605711e6d204", "College Physics 2e"),
    "college-success": ("e8668a14-9a7d-4d74-b58c-3681f8351224", "College Success"),
    "concepts-biology": ("b3c1e1d2-839c-42b0-a314-e119a8aafbdd", "Concepts of Biology"),
    "contemporary-mathematics": ("7193a423-3ad7-4ac6-98dd-90c70e4724b7", "Contemporary Mathematics"),
    "elementary-algebra-2e": ("55931856-c627-418b-a56f-1dd0007683a8", "Elementary Algebra 2e"),
    "entrepreneurship": ("d380510e-6145-4625-b19a-4fa68204b6b1", "Entrepreneurship"),
    "foundations-information-systems": ("372b4fed-e101-433d-9ba2-6ab71f087543", "Foundations of Information Systems"),
    "fundamentals-nursing": ("4738cffb-5d2b-49c0-8368-47cb6dafdaa6", "Fundamentals of Nursing"),
    "intermediate-algebra-2e": ("4664c267-cd62-4a99-8b28-1cb9b3aee347", "Intermediate Algebra 2e"),
    "introduction-anthropology": ("cf0085c6-528c-4101-ad26-19c612c5a2fa", "Introduction to Anthropology"),
    "introduction-behavioral-neuroscience": ("44175f46-f8f3-41e4-ab0d-35c454db6db8", "Introduction to Behavioral Neuroscience"),
    "introduction-business-2e": ("71e876a1-22c3-4259-be71-f32796a23e8c", "Introduction to Business 2e"),
    "introduction-computer-science": ("4f06ce31-1d04-410f-8328-ac4e02c4f217", "Introduction to Computer Science"),
    "introduction-intellectual-property": ("1b4ee0ce-ee89-44fa-a5e7-a0db9f0c94b1", "Introduction to Intellectual Property"),
    "introduction-philosophy": ("fe58be6f-3b61-4e16-b3b6-db6924f0b2f2", "Introduction to Philosophy"),
    "introduction-political-science": ("89060098-2918-4037-8ebe-d90622d7a6bf", "Introduction to Political Science"),
    "introduction-python-programming": ("8d08a72f-5463-4856-b05c-58b0d65f5e61", "Introduction to Python Programming"),
    "introduction-sociology-3e": ("746f171e-0d6a-4ef2-b69d-367880872f4a", "Introduction to Sociology 3e"),
    "introductory-business-statistics-2e": ("547026cb-a330-4809-94bf-126be5f62381", "Introductory Business Statistics 2e"),
    "introductory-statistics-2e": ("c4b474e4-4e3b-4232-b35c-2c3535bfae73", "Introductory Statistics 2e"),
    "lifespan-development": ("03481f82-baf1-407d-9bac-e614dae0a694", "Lifespan Development"),
    "maternal-newborn-nursing": ("63229ab9-f9ed-4be4-9d2b-ad5035a02f72", "Maternal-Newborn Nursing"),
    "medical-surgical-nursing": ("cede1974-4a2e-47e9-bf60-8ab91962bb1f", "Medical-Surgical Nursing"),
    "microbiology": ("e42bd376-624b-4c0f-972f-e0c57998e765", "Microbiology"),
    "nutrition": ("7db4d55f-5c0e-4c05-8b72-841685444165", "Nutrition for Nurses"),
    "organic-chemistry": ("6c2f7d1d-fbad-42e8-b977-9b903e6cb83b", "Organic Chemistry: A Tenth Edition"),
    "organizational-behavior": ("2d941ab9-ac5b-4eb8-b21c-965d36a4f296", "Organizational Behavior"),
    "pharmacology": ("2f805b43-bce4-4379-add2-4fbf46700e4c", "Pharmacology for Nurses"),
    "physics": ("cce64fde-f448-43b8-ae88-27705cceb0da", "Physics"),
    "population-health": ("9331ec14-7ea7-4415-a8dd-ee34f0c5f9c4", "Population Health for Nurses"),
    "prealgebra-2e": ("f0fa90be-fca8-43c9-9aad-715c0a2cee2b", "Prealgebra 2e"),
    "precalculus-2e": ("f021395f-fd63-46cd-ab95-037c6f051730", "Precalculus 2e"),
    "principles-financial-accounting": ("9ab4ba6d-1e48-486d-a2de-38ae1617ca84", "Principles of Accounting, Volume 1: Financial Accounting"),
    "principles-managerial-accounting": ("920d1c8a-606c-4888-bfd4-d1ee27ce1795", "Principles of Accounting, Volume 2: Managerial Accounting"),
    "principles-data-science": ("54ef6090-af3e-47f9-8277-4a312aff4b2c", "Principles of Data Science"),
    "principles-economics-3e": ("4c34671f-b057-4918-8796-38ca1b2f4151", "Principles of Economics 3e"),
    "principles-finance-2e": ("b8bda7b2-debc-47eb-8372-2639d8ef8b03", "Principles of Finance 2e"),
    "principles-management": ("c3acb2ab-7d5c-45ad-b3cd-e59673fedd4e", "Principles of Management"),
    "principles-marketing": ("2731eee8-0eb1-4d80-ae83-01b4af642ff6", "Principles of Marketing"),
    "psychiatric-mental-health": ("652f4496-b33e-4b0f-8c8c-a712da36c7a3", "Psychiatric-Mental Health Nursing"),
    "psychology-2e": ("06aba565-9432-40f6-97ee-b8a361f118a8", "Psychology 2e"),
    "statistics": ("394a1101-fd8f-4875-84fa-55f15b06ba66", "Statistics"),
    "us-history": ("a7ba2fb8-8925-4987-b182-5f4429d48daa", "U.S. History"),
    "university-physics-volume-1": ("d50f6e32-0fda-46ef-a362-9bd36ca7c97d", "University Physics Volume 1"),
    "university-physics-volume-2": ("7a0f9770-1c44-4acd-9920-1cd9a99f2a1e", "University Physics Volume 2"),
    "university-physics-volume-3": ("af275420-6050-4707-995c-57b9cc13c358", "University Physics Volume 3"),
    "world-history-volume-1": ("685e3163-1032-4529-bb3a-f97a54407214", "World History, Volume 1: to 1500"),
    "world-history-volume-2": ("685e3163-1032-4529-bb3a-f97a54412704", "World History, Volume 2: from 1400"),
    "writing-guide": ("ee7ce46b-0972-4b2c-bc6e-8998c785cd57", "Writing Guide with Handbook"),
    "cálculo-volumen-1": ("8635f0be-e734-4cd1-a10e-8063e5b863b6", "Cálculo volumen 1"),
    "cálculo-volumen-2": ("8079f22f-c0a0-43ed-bb35-871d8d9743f3", "Cálculo volumen 2"),
    "cálculo-volumen-3": ("21b1d0df-a716-4205-8e86-0d0787b2c991", "Cálculo volumen 3"),
    "física-universitaria-volumen-1": ("175c88b6-f89b-4eba-9514-bc45e2139a1d", "Física universitaria volumen 1"),
    "física-universitaria-volumen-2": ("da02605d-6d69-447c-a9b9-caf06dc4f413", "Física universitaria volumen 2"),
    "física-universitaria-volumen-3": ("b647a9b9-7631-45a1-a8e7-5acc3a44fc01", "Física universitaria volumen 3"),
    "introducción-estadística": ("e53d6c8b-fd9e-4a28-8930-c564ca6fd77d", "Introducción a la estadística"),
    "introducción-estadística-empresarial": ("f346fe75-ae39-4d11-ad32-d80c03df58cb", "Introducción a la estadística empresarial"),
    "precálculo-2ed": ("52f5163f-a7e1-4545-b0fa-8001df262ca9", "Precálculo 2ed"),
    "química-2ed": ("462aa3f1-d65d-4cd9-a5ee-3214f95769b8", "Química 2ed"),
    "química-comenzando-átomos-2ed": ("9702782f-fd50-4310-92ac-d29d39065419", "Química: Comenzando con los átomos 2ed"),
}
# End pages that only list or ask, so they never explain anything. They match every search, because they repeat every term.
_LISTS = re.compile(
    r"\b(?:summary|key (?:terms|equations|concepts|takeaways|concept)|review|exercises|questions?|problems|references|index|glossary|answer key|bibliography|homework|endnotes|test prep|"
    r"chapter outline|preface|suggested|assessments?|projects?|resumen|revisión|términos|ecuaciones clave|conceptos clave|ejercicios|preguntas|problemas|prefacio|índice)\b", re.I)
SPANISH = {slug for slug in BOOKS if re.search(r"volumen|2ed$|^introducción|^química", slug)}
_release: tuple[float, str, dict[str, str]] | None = None
_contents: dict[str, dict[str, str]] = {}
_chapters: OrderedDict[str, dict[str, Any] | None] = OrderedDict()


def titles() -> str:
    """The list a planning prompt chooses from."""
    return "; ".join(f"{slug} ({title})" if title.lower().replace(" ", "-") != slug else slug for slug, (_, title) in BOOKS.items())


def _get(url: str, **params: Any) -> Any:
    reply = httpx.get(SITE + url, params=params, headers=UA, timeout=15, follow_redirects=True)
    reply.raise_for_status()
    return reply.json()


def _current() -> tuple[str, dict[str, str]]:
    """Where today's editions are kept, and the version of each book."""
    global _release
    if _release is None or _release[0] < time.time() - DAY:
        data = _get("/rex/release.json")
        _release = (time.time(), str(data["archiveUrl"]), {k: str(v["defaultVersion"]) for k, v in data["books"].items() if not v.get("retired")})
    return _release[1], _release[2]


def search(query: str, slugs: list[str], english: str = "") -> list[dict[str, Any]]:
    """The chapters of these books that best answer the query. `english` is the same query for the English books."""
    archive, versions = _current()
    edition = archive.rsplit("/", 1)[-1]
    wanted = [(slug, *BOOKS[slug]) for slug in slugs[:MOST_BOOKS] if slug in BOOKS and BOOKS[slug][0] in versions]

    def one(book: tuple[str, str, str]) -> list[dict[str, Any]]:
        slug, key, title = book
        name = f"{key}@{versions[key]}"
        asked = keywords(query if slug in SPANISH else english or query)
        scores: dict[str, float] = {}
        # Their search wants every word in one paragraph, so a long question finds nothing until it is shortened.
        for most in range(len(asked), 0, -1):
            found = _get("/open-search/api/v0/search", q=" ".join(asked[:most]), index_strategy="i1", search_strategy="s1", books=f"{edition}/{name}")
            hits = found.get("hits", {}).get("hits", [])
            if hits:
                break
        else:
            return []
        for hit in hits:
            page = str(hit["_source"]["page_id"]).split("@")[0]
            scores[page] = scores.get(page, 0.0) + float(hit.get("_score") or 0)
        out: list[dict[str, Any]] = []
        explaining = _sections(f"{archive}/contents/{name}.json")
        # A chapter named after the topic explains it. One that only mentions it often doesn't.
        for page, called in explaining.items():
            shared = len(set(keywords(called)) & set(asked)) / max(len(asked), 1)
            if page in scores or shared > 0.6:
                scores[page] = scores.get(page, 0.0) * (1 + shared) + 20 * shared
        for page in sorted((p for p in scores if p in explaining), key=lambda p: -scores[p])[:PAGES_A_BOOK + 1]:
            chapter = _chapter(f"{archive}/contents/{name}:{page}.json", slug, title)
            out += [chapter] if chapter else []
            if len(out) == PAGES_A_BOOK:
                break
        return out

    with ThreadPoolExecutor(max_workers=MOST_BOOKS) as pool:
        return [page for pages in pool.map(one, wanted) for page in pages]


def _sections(url: str) -> dict[str, str]:
    """The pages of a book that explain something, by id."""
    if url not in _contents:
        found: dict[str, str] = {}

        def walk(node: dict[str, Any]) -> None:
            kids = node.get("contents") or []
            title = " ".join(html.fromstring(f"<p>{node.get('title') or ''}</p>").text_content().split())
            if not kids and not _LISTS.search(title):
                found[str(node["id"]).split("@")[0]] = title
            for kid in kids:
                walk(kid)

        walk(_get(url)["tree"])
        _contents[url] = found
        while len(_contents) > 30:
            _contents.pop(next(iter(_contents)))
    return _contents[url]


def _chapter(url: str, slug: str, book: str) -> dict[str, Any] | None:
    if url not in _chapters:
        data = _get(url)
        text = plain(str(data.get("content") or ""))
        _chapters[url] = {
            "title": f"{data['title']} ({book}, OpenStax)", "url": f"{SITE}/books/{slug}/pages/{data['slug']}",
            "text": text, "provider": "OpenStax", "rating": TEXTBOOK,
        } if len(text) > 600 and data.get("slug") else None
        while len(_chapters) > KEPT:
            _chapters.popitem(last=False)
    return _chapters[url]


# ---------------------------------------------------------------- reading a chapter

def _said(node: Any) -> str:
    """An equation as one line of plain text, such as S = k ln(W) or (a + b)/(2)."""
    tag = str(node.tag).rsplit("}", 1)[-1]
    if tag in ("annotation", "annotation-xml"):
        return ""
    kids = [k for k in node if isinstance(k.tag, str)]
    if not kids:
        return " ".join((node.text or "").split())
    parts = [_said(k) for k in kids]
    if tag == "mfrac" and len(parts) == 2:
        return f"({parts[0]})/({parts[1]})"
    if tag in ("msup", "msub") and len(parts) == 2:
        mark = "^" if tag == "msup" else "_"
        return parts[0] + mark + (parts[1] if len(parts[1]) == 1 else f"({parts[1]})")
    if tag == "msubsup" and len(parts) == 3:
        return f"{parts[0]}_({parts[1]})^({parts[2]})"
    if tag == "msqrt":
        return f"sqrt({' '.join(parts)})"
    return " ".join(p for p in parts if p)


def plain(content: str) -> str:
    """A chapter's paragraphs, without exercises, figures and navigation."""
    if not content.strip():
        return ""
    tree = html.fromstring(content)
    for node in tree.xpath("//*[local-name()='math']"):
        said = f" {_said(node)} "
        tail = node.tail or ""
        before, parent = node.getprevious(), node.getparent()
        if before is not None:
            before.tail = (before.tail or "") + said + tail
        else:
            parent.text = (parent.text or "") + said + tail
        node.tail = None
        parent.remove(node)
    for node in tree.xpath("//*[@data-type='exercise' or @data-type='metadata' or self::script or self::style or self::figure or self::h1 or contains(@class,'os-figure')]"):
        node.drop_tree()
    out = []
    for node in tree.iter("p", "li", "h2", "h3", "h4", "tr", "div"):
        if node.tag == "div" and node.get("data-type") != "equation" or node.tag == "li" and node.find(".//p") is not None:
            continue
        cells = [" ".join(c.text_content().split()) for c in node.findall("./td") + node.findall("./th")] if node.tag == "tr" else []
        text = " | ".join(cells) if cells else " ".join(node.text_content().split())
        if text:
            out.append(re.sub(r"\s+([,.;:)])", r"\1", text))
    return "\n\n".join(out)
