"""HTTP routes for the topic plan and the teacher's own material."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from . import db, derived, documents, export, jobs, llm, loop_db, office, planner

router = APIRouter(prefix="/api")

Kind = Literal["hook", "refresher", "explain", "example", "practice", "activity", "discussion", "check", "recap", "watch"]


class Section(BaseModel):
    title: str = Field(max_length=200)
    kind: Kind
    minutes: int = Field(ge=0, le=120)
    covers: str = Field("", max_length=400)


class Need(BaseModel):
    question: str = Field(max_length=300)
    queries: list[str] = []


class PlanChanges(BaseModel):
    sections: list[Section] | None = None
    needs: list[Need] | None = None
    forms: list[str] | None = None
    country: str | None = Field(None, max_length=80)


@router.get("/lessons/{lesson_id}/plan")
def read_plan(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    return {"plan": lesson["plan"], "misconceptions": loop_db.list_misconceptions(lesson_id)}


@router.put("/lessons/{lesson_id}/plan")
def edit_plan(lesson_id: str, body: PlanChanges) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    if not lesson["plan"]:
        raise HTTPException(409, "This lesson has no plan yet.")
    if db.is_claimed(lesson_id):
        raise HTTPException(409, "Wait for the current step to finish.")
    try:
        plan = planner.edit(lesson, body.model_dump(exclude_none=True))
    except planner.PlanError as exc:
        raise HTTPException(422, str(exc)) from exc
    fields: dict[str, Any] = {}
    if body.country is not None:
        fields["country"] = " ".join(body.country.split())
        plan["ask_country"] = bool(plan["country_note"]) and not fields["country"]
    db.update_lesson(lesson_id, plan=plan, **fields)
    return read_plan(lesson_id)


# ---------------------------------------------------------------- material made from the lesson

class Derive(BaseModel):
    kind: Literal["support", "stretch", "notes", "worksheet", "slides"]


class DerivedText(BaseModel):
    content: str = Field(min_length=1, max_length=200_000)


WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SLIDES = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _lesson(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    return lesson


def _derived(lesson: dict[str, Any], kind: str) -> dict[str, Any]:
    found = derived.get(lesson, kind)
    if found is None:
        raise HTTPException(404, "This hasn't been made yet.")
    return found


def _download(data: bytes, media: str, name: str) -> Response:
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/lessons/{lesson_id}/derived")
def list_derived(lesson_id: str) -> list[dict[str, Any]]:
    """`stale` means the lesson has changed since this was made."""
    return derived.listing(_lesson(lesson_id))


@router.post("/lessons/{lesson_id}/derived", status_code=202)
def make_derived(lesson_id: str, body: Derive) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    if not lesson["content"].strip():
        raise HTTPException(409, "Write the lesson first.")
    if not llm.is_configured():
        raise HTTPException(503, "No API key is set. Add it to .env and restart.")
    try:
        job = jobs.submit("derive", lesson_id, {"kind": body.kind})
    except jobs.Busy as exc:
        raise HTTPException(409, str(exc)) from exc
    return {k: job[k] for k in ("id", "lesson_id", "kind", "status", "error", "result")}


@router.put("/lessons/{lesson_id}/derived/{kind}")
def edit_derived(lesson_id: str, kind: str, body: DerivedText) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    _derived(lesson, kind)
    if not derived.edit(lesson, kind, body.content):
        raise HTTPException(422, "Slides are edited in PowerPoint.")
    return _derived(lesson, kind)


@router.delete("/lessons/{lesson_id}/derived/{kind}", status_code=204)
def delete_derived(lesson_id: str, kind: str) -> Response:
    if not derived.delete(_lesson(lesson_id), kind):
        raise HTTPException(404, "This hasn't been made yet.")
    return Response(status_code=204)


@router.get("/lessons/{lesson_id}/docx")
def lesson_docx(lesson_id: str, student: bool = False) -> Response:
    """The lesson as Word. `student` leaves out notes meant for the teacher."""
    lesson = _lesson(lesson_id)
    if not lesson["content"].strip():
        raise HTTPException(409, "There is no lesson text to export yet.")
    return _download(office.docx(lesson, student=student), WORD, f"{export.slug(lesson['title'])}.docx")


@router.get("/lessons/{lesson_id}/derived/{kind}/docx")
def derived_docx(lesson_id: str, kind: str, student: bool = False) -> Response:
    """`student` leaves out teacher notes, and the answers of a worksheet."""
    lesson = _lesson(lesson_id)
    found = _derived(lesson, kind)
    if kind == "slides":
        raise HTTPException(422, "Slides are downloaded as PowerPoint.")
    text, space = found["content"], None
    if student and kind == "worksheet":
        text, space = derived.without_answers(text, lesson), derived.answer_space(text, lesson)
    data = office.docx(lesson, text, student=student, sources=kind != "worksheet", space=space)
    return _download(data, WORD, f"{export.slug(lesson['title'])}-{kind}.docx")


@router.get("/lessons/{lesson_id}/pptx")
def lesson_pptx(lesson_id: str) -> Response:
    lesson = _lesson(lesson_id)
    return _download(office.pptx(lesson, _derived(lesson, "slides")["slides"]), SLIDES, f"{export.slug(lesson['title'])}.pptx")


# ---------------------------------------------------------------- the teacher's material

@router.get("/documents")
def list_documents() -> list[dict[str, Any]]:
    return documents.listing()


@router.post("/documents", status_code=201)
def upload_document(file: UploadFile) -> dict[str, Any]:
    """Usable at once. Meaning-based search is added in the background."""
    try:
        doc = documents.add(file.filename or "document", file.file.read(documents.MAX_BYTES + 1))
    except documents.DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    if llm.is_configured():
        jobs.submit("index_document", None, {"document_id": doc["id"]})
    return doc


@router.get("/documents/{document_id}/pages/{page}")
def read_page(document_id: str, page: int) -> Response:
    text = documents.page_text(document_id, page)
    if text is None:
        raise HTTPException(404, "Page not found.")
    return PlainTextResponse(text, headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str) -> Response:
    if not documents.remove(document_id):
        raise HTTPException(404, "File not found.")
    return Response(status_code=204)
