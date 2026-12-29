"""Routes for PDFs: download, page previews and the class report."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from io import BytesIO
from typing import Any, Annotated, Literal

import pypdfium2 as pdfium
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from . import db, export, loop_api, loop_db, pdf
from .locks import PDFIUM

router = APIRouter(prefix="/api")
_built: OrderedDict[str, bytes] = OrderedDict()
_lock = threading.Lock()  # one build at a time, so opening the preview doesn't build the same file twice
KEEP = 8


def _options(
    edition: Annotated[Literal["teacher", "student"], Query()] = "teacher",
    paper: Annotated[Literal["a4", "letter"], Query()] = "a4",
    ink: Annotated[Literal["full", "light"], Query()] = "full",
) -> pdf.Options:
    return pdf.Options(edition, paper, ink)


Opts = Annotated[pdf.Options, Depends(_options)]


def _lesson(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    if not lesson["content"]:
        raise HTTPException(409, "There is no lesson text to put in a PDF yet.")
    return lesson


def _key(lesson: dict[str, Any], o: pdf.Options) -> str:
    seen = [lesson[k] for k in ("title", "objective", "audience", "content", "research", "qc_facts", "qc_teaching", "qc_class")]
    return hashlib.sha256(json.dumps([seen, repr(o)], default=str, sort_keys=True).encode()).hexdigest()[:20]


def _file(lesson: dict[str, Any], o: pdf.Options) -> tuple[str, bytes]:
    key = _key(lesson, o)
    with _lock:
        if key not in _built:
            _built[key] = pdf.build(lesson, o)
            while len(_built) > KEEP:
                _built.popitem(last=False)
        _built.move_to_end(key)
        return key, _built[key]


def _send(data: bytes, name: str, inline: bool) -> Response:
    how = "inline" if inline else "attachment"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'{how}; filename="{name}.pdf"'})


@router.get("/lessons/{lesson_id}/pdf")
def lesson_pdf(lesson_id: str, o: Opts, inline: bool = False) -> Response:
    lesson = _lesson(lesson_id)
    return _send(_file(lesson, o)[1], f"{export.slug(lesson['title'])}-{'handout' if o.student else 'teacher-edition'}", inline)


@router.get("/lessons/{lesson_id}/pdf/info")
def lesson_pdf_info(lesson_id: str, o: Opts) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    key, data = _file(lesson, o)
    with PDFIUM:
        doc = pdfium.PdfDocument(data)
        pages = len(doc)
        doc.close()
    w, h = o.size
    return {"key": key, "pages": pages, "ratio": w / h, "bytes": len(data), "warnings": pdf.warnings_for(lesson, o)}


@router.get("/lessons/{lesson_id}/pdf/pages/{number}.jpg")
def lesson_pdf_page(lesson_id: str, number: int, o: Opts, width: Annotated[int, Query(ge=120, le=1800)] = 900) -> Response:
    _, data = _file(_lesson(lesson_id), o)
    with PDFIUM:
        doc = pdfium.PdfDocument(data)
        try:
            if not 1 <= number <= len(doc):
                raise HTTPException(404, "There is no such page.")
            image = doc[number - 1].render(scale=width / o.size[0]).to_pil().convert("RGB")
        finally:
            doc.close()
    out = BytesIO()
    image.save(out, "JPEG", quality=86)
    # The address carries the content key, so a page image never goes stale.
    return Response(out.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/quizzes/{quiz_id}/report.pdf")
def class_report(quiz_id: str, o: Opts, inline: bool = False) -> Response:
    quiz = loop_db.get_quiz(quiz_id)
    if quiz is None:
        raise HTTPException(404, "Quiz not found.")
    found = loop_api.read_results(quiz_id)
    if not found["respondents"]:
        raise HTTPException(409, "There are no answers to report yet.")
    lesson = db.get_lesson(quiz["lesson_id"])
    assert lesson is not None
    with _lock:
        data = pdf.report(lesson, quiz, found, o)
    return _send(data, f"{export.slug(lesson['title'])}-class-report", inline)
