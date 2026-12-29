"""HTTP routes for the topic plan and the teacher's own material."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from . import db, documents, jobs, llm, loop_db, planner

router = APIRouter(prefix="/api")

Kind = Literal["hook", "explain", "example", "practice", "activity", "discussion", "check", "recap", "watch"]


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
