"""The teacher's own material: reading files by page and finding the right passage.

Search combines meaning (embeddings) with exact words, because each misses things
the other finds. If embeddings are unavailable, word search still works.
Original files aren't kept; only their text, by page.
"""

from __future__ import annotations

import logging
import re
import time
import zipfile
from io import BytesIO
from pathlib import PurePath
from typing import Any
from xml.etree import ElementTree

import numpy as np
import pypdfium2 as pdfium
import sqlalchemy as sa

from . import db, jobs, llm, matching, pace
from .config import settings
from .locks import PDFIUM
from .scripts import SENTENCE_END
from .scope import mine, owner
from .schema import chunks, documents, jobs as jobs_table

log = logging.getLogger("lectern.documents")

MAX_BYTES = 60 * 1024 * 1024
MAX_PAGES = 2000
MAX_CHARS = 6_000_000
MAX_UNZIPPED = 200 * 1024 * 1024
CHUNK = 1200
EMBED_AT_ONCE = 50
EMBED_A_MINUTE = 90          # the free Gemini allowance is 100 pieces a minute
WORDS_WEIGHT = 0.3           # against closeness in meaning; chosen in docs/TUNING.md
KEEP_TRYING = 7 * 86_400     # seconds after the upload


class DocumentError(jobs.JobError):
    pass


# ---------------------------------------------------------------- reading files

def read_pages(name: str, data: bytes) -> list[tuple[int, str]]:
    """(page number, text) for each page with text. Slides count as pages; Word files are one page."""
    suffix = PurePath(name).suffix.lower()
    if data[:5] == b"%PDF-":
        pages = _pdf(data)
    elif data[:2] == b"PK" and suffix in (".docx", ".pptx"):
        pages = _office(data, suffix)
    elif suffix in (".txt", ".md", ".markdown"):
        try:
            pages = [(1, data.decode("utf-8-sig"))]
        except UnicodeDecodeError:
            pages = [(1, data.decode("cp1252", errors="replace"))]
    else:
        raise DocumentError("Upload a PDF, Word (.docx), PowerPoint (.pptx) or text file.")
    pages = [(n, _tidy(t)) for n, t in pages]
    pages = [(n, t) for n, t in pages if len(t) > 20]
    total = sum(len(t) for _, t in pages)
    if total < 200:
        raise DocumentError(
            "No readable text was found. If this is a scan, its pages are pictures. Upload a version with selectable text."
        )
    if total > MAX_CHARS:
        raise DocumentError("This file has too much text. Upload the chapters you need.")
    return pages


def _tidy(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").replace("\ufffe", "").replace("\u00ad", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # words split across lines
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _pdf(data: bytes) -> list[tuple[int, str]]:
    with PDFIUM:
        return _pdf_text(data)


def _pdf_text(data: bytes) -> list[tuple[int, str]]:
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise DocumentError("This PDF couldn't be opened. It may be damaged or password-protected.") from exc
    try:
        if len(doc) > MAX_PAGES:
            raise DocumentError(f"This PDF has {len(doc)} pages. The limit is {MAX_PAGES}.")
        out = []
        for i in range(len(doc)):
            page = doc[i]
            text = page.get_textpage()
            out.append((i + 1, text.get_text_bounded()))
            text.close()
            page.close()
        return out
    finally:
        doc.close()


def _office(data: bytes, suffix: str) -> list[tuple[int, str]]:
    def text_of(raw: bytes) -> str:
        paragraphs = []
        for p in ElementTree.fromstring(raw).iter():
            if p.tag.endswith("}p"):
                paragraphs.append("".join(t.text or "" for t in p.iter() if t.tag.endswith("}t")))
        return "\n\n".join(x for x in paragraphs if x.strip())

    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise DocumentError("This file is too large once opened.")
            if suffix == ".docx":
                return [(1, text_of(z.read("word/document.xml")))]
            slides = sorted(
                (int(m.group(1)), n) for n in z.namelist() if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", n))
            )
            return [(n, text_of(z.read(path))) for n, path in slides]
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise DocumentError("This file couldn't be opened. It may be damaged.") from exc


def split(text: str, size: int = CHUNK) -> list[str]:
    """Pieces of about `size` characters that end at paragraph or sentence boundaries."""
    parts: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = " ".join(paragraph.split())
        if len(paragraph) <= size:
            parts.append(paragraph)
            continue
        for sentence in re.split(SENTENCE_END, paragraph):
            parts += [sentence[i:i + size] for i in range(0, len(sentence), size)]
    out, current = [], ""
    for part in parts:
        if current and len(current) + len(part) > size:
            out.append(current)
            current = ""
        current = f"{current}\n{part}".strip()
    if current:
        out.append(current)
    return out


# ---------------------------------------------------------------- storing

def add(name: str, data: bytes) -> dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise DocumentError(f"This file is over {MAX_BYTES // 1024 // 1024} MB.")
    pages = read_pages(name, data)
    row = {
        "id": db.new_id(), "title": PurePath(name).stem.replace("_", " ")[:200] or "Untitled", "pages": pages[-1][0],
        "characters": sum(len(t) for _, t in pages), "embedded_with": None, "created_at": time.time(), "owner_id": owner(),
    }
    pieces = [{"document_id": row["id"], "page": n, "text": piece} for n, text in pages for piece in split(text)]
    with db.write() as conn:
        conn.execute(documents.insert().values(**row))
        conn.execute(chunks.insert(), pieces)
    return {k: v for k, v in row.items() if k != "owner_id"}


@jobs.handler("index_document")
def index(_: str | None, document_id: str) -> dict[str, Any]:
    """Add meaning-based search, continuing where an earlier try stopped. Until the whole file is done, word
    search is used: half an index would only ever suggest the pages it has reached."""
    c = chunks.c
    while True:
        with db.read() as conn:
            batch = db.many(conn, sa.select(c.id, c.text).where(c.document_id == document_id, c.embedding.is_(None)).order_by(c.id).limit(EMBED_AT_ONCE))
        if not batch:
            break
        if settings.llm_provider == "gemini":  # the free allowance counts pieces a minute, not calls
            pace.wait_turn("embed", 60 * len(batch) / EMBED_A_MINUTE)
        vectors = llm.embed([b["text"] for b in batch])
        with db.write() as conn:
            for b, v in zip(batch, vectors, strict=True):
                conn.execute(chunks.update().where(c.id == b["id"]).values(embedding=v))
    with db.write() as conn:
        conn.execute(documents.update().where(documents.c.id == document_id).values(embedded_with=llm.embedder()))
    return {"document_id": document_id}


def resume_indexing(now: float | None = None) -> int:
    """Continue files whose indexing stopped, for example because a free allowance ran out."""
    now = now or time.time()
    if not llm.is_configured() or not llm.embedder():
        return 0
    with db.read() as conn:
        active = {j["args"].get("document_id") for j in db.many(conn, sa.select(jobs_table.c.args).where(
            jobs_table.c.kind == "index_document", jobs_table.c.status.in_(("pending", "running"))))}
        waiting = conn.execute(sa.select(documents.c.id).where(
            documents.c.embedded_with.is_(None), documents.c.created_at > now - KEEP_TRYING).order_by(documents.c.created_at)).scalars().all()
    todo = [d for d in waiting if d not in active]
    # One at a time: they share one allowance.
    if active or not todo:
        return 0
    jobs.submit("index_document", None, {"document_id": todo[0]})
    return 1


def listing() -> list[dict[str, Any]]:
    with db.read() as conn:
        return db.many(conn, sa.select(*(c for c in documents.c if c.name != "owner_id")).where(mine(documents)).order_by(documents.c.created_at.desc()))


def existing(ids: list[str]) -> list[dict[str, Any]]:
    if not ids:
        return []
    with db.read() as conn:
        return db.many(conn, sa.select(documents).where(documents.c.id.in_(ids), mine(documents)))


def page_text(document_id: str, page: int) -> str | None:
    c = chunks.c
    with db.read() as conn:
        rows = conn.execute(sa.select(c.text).join(documents, documents.c.id == c.document_id).where(c.document_id == document_id, c.page == page, mine(documents)).order_by(c.id)).scalars().all()
    return "\n\n".join(rows) or None


def full_text(document_id: str, most: int) -> str:
    """The start of a file, up to `most` characters."""
    c = chunks.c
    out, size = [], 0
    with db.read() as conn:
        for text in conn.execute(sa.select(c.text).where(c.document_id == document_id).order_by(c.id)).scalars():
            out.append(text)
            size += len(text) + 2
            if size > most:
                break
    return "\n\n".join(out)[:most]


def remove(document_id: str) -> bool:
    with db.write() as conn:
        return conn.execute(documents.delete().where(documents.c.id == document_id, mine(documents))).rowcount == 1


# ---------------------------------------------------------------- finding passages

def _by_words(rows: list[dict[str, Any]], query: str) -> dict[int, float]:
    """How well each passage's words fit, from 0 to 1. Passages that share none are left out."""
    scores = matching.score([r["text"] for r in rows], query)
    return {rows[i]["id"]: float(scores[i]) for i in np.flatnonzero(scores)}


def _by_meaning(document_ids: list[str], query: str, limit: int, also: list[int]) -> dict[int, float]:
    """How close passages are in meaning: the closest `limit`, and those in `also`."""
    c = chunks.c
    with db.read() as conn:
        ready = list(conn.execute(sa.select(documents.c.id).where(documents.c.id.in_(document_ids), documents.c.embedded_with == llm.embedder())).scalars())
    if not ready:
        return {}
    where = (c.document_id.in_(ready), c.embedding.is_not(None))
    try:
        vector = llm.embed([query], query=True)[0]
    except llm.LLMError as exc:
        log.warning("meaning search unavailable, using words only: %s", exc)
        return {}
    with db.read() as conn:
        if conn.dialect.name == "postgresql":
            # Exact comparison within these documents. An approximate index would be faster but can miss passages.
            distance = c.embedding.op("<=>", return_type=sa.Float)(vector)
            near = list(conn.execute(sa.select(c.id, distance).where(*where).order_by(distance).limit(limit)))
            near += list(conn.execute(sa.select(c.id, distance).where(*where, c.id.in_(also))))
            return {i: 1 - float(d) for i, d in near}
        rows = conn.execute(sa.select(c.id, c.embedding).where(*where)).all()
    if not rows:
        return {}
    matrix = np.array([r[1] for r in rows], dtype=np.float32)
    target = np.array(vector, dtype=np.float32)
    closeness = matrix @ target / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(target) + 1e-9)
    return {r[0]: float(x) for r, x in zip(rows, closeness)}


def search(document_ids: list[str], query: str, limit: int = 4) -> list[dict[str, Any]]:
    """Best passages as {document_id, title, page, text}.

    Meaning leads and shared words add to it. Adding the scores, not the positions, keeps a chance word match
    from outranking a passage that answers the question, above all when the textbook is in another language.
    """
    if not document_ids:
        return []
    c = chunks.c
    with db.read() as conn:
        rows = db.many(conn, sa.select(c.id, c.document_id, c.page, c.text, documents.c.title)
                       .join(documents, documents.c.id == c.document_id).where(c.document_id.in_(document_ids), mine(documents)))
    words = _by_words(rows, query)
    likely = sorted(words, key=lambda i: -words[i])[:20]
    meaning = _by_meaning(document_ids, query, 20, likely)
    # A file that isn't indexed yet has no closeness, so its passages start level with the least related ones.
    least = min(meaning.values(), default=0.0)
    total = {i: meaning.get(i, least) + WORDS_WEIGHT * words.get(i, 0.0) for i in {*likely, *meaning}}
    by_id = {r["id"]: r for r in rows}
    best = sorted((i for i in total if i in by_id), key=lambda i: (-total[i], i))[:limit]
    return [{k: v for k, v in by_id[i].items() if k != "id"} for i in best]
