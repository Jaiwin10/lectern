"""HTTP routes for courses."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import courses, db, documents, export, jobs, llm, locale_data, office, pipeline
from .library_api import WORD

router = APIRouter(prefix="/api/courses")


class NewCourse(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    # Either the text, or an uploaded file to read it from.
    syllabus: str = Field("", max_length=courses.MOST_TEXT)
    syllabus_document: str | None = None
    lessons: int | None = Field(None, ge=2, le=courses.MAX_ENTRIES)
    level: str = ""
    minutes: int = Field(45, ge=20, le=120)
    language: str = "en"
    country: str = Field("", max_length=80)
    audience: str = Field("", max_length=200)
    document_ids: list[str] = Field([], max_length=20)
    class_id: str | None = None


class Entry(BaseModel):
    id: str | None = None
    title: str = Field(max_length=300)
    objective: str = Field(max_length=1000)
    needs: list[str] = []


class CourseChanges(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=150)
    class_id: str | None = None
    entries: list[Entry] | None = Field(None, max_length=200)


class StartLesson(BaseModel):
    review_plan: bool = True


def _course(course_id: str) -> dict[str, Any]:
    found = courses.get(course_id)
    if found is None:
        raise HTTPException(404, "Course not found.")
    return found


def _need_ai() -> None:
    if not llm.is_configured():
        raise HTTPException(503, "No API key is set. Add it to .env and restart.")


def _map(course_id: str, lessons: int | None) -> dict[str, Any]:
    job = jobs.submit("course_map", None, {"course_id": course_id, "lessons": lessons})
    return {k: job[k] for k in ("id", "lesson_id", "kind", "status", "error", "result")}


@router.get("")
def list_courses() -> list[dict[str, Any]]:
    return courses.listing()


@router.post("", status_code=202)
def create_course(body: NewCourse) -> dict[str, Any]:
    """Create the course and start mapping its syllabus. Wait for `job`, then read the course."""
    _need_ai()
    if body.level and body.level not in locale_data.LEVELS or body.language not in locale_data.LANGUAGES:
        raise HTTPException(422, "Choose a level and language from the lists.")
    ids = list(dict.fromkeys(body.document_ids))
    if len(documents.existing(ids)) != len(ids):
        raise HTTPException(422, "One of the uploaded files is no longer available.")
    if not courses.class_exists(body.class_id):
        raise HTTPException(404, "Class not found.")
    syllabus = body.syllabus.strip()
    if body.syllabus_document:
        if not documents.existing([body.syllabus_document]):
            raise HTTPException(422, "The syllabus file is no longer available.")
        syllabus = f"{syllabus}\n\n{documents.full_text(body.syllabus_document, courses.MOST_TEXT + 100)}".strip()
        if len(syllabus) > courses.MOST_TEXT:
            raise HTTPException(422, "That file is longer than a syllabus. Upload only the pages that list the topics, or paste them.")
    if len(syllabus) < 20:
        raise HTTPException(422, "Paste the syllabus, or choose a file that contains it.")
    options = {**body.model_dump(include=set(courses.SETTINGS)), "document_ids": ids}
    course = courses.create(body.title, syllabus, options, body.class_id)
    return {"id": course["id"], "job": _map(course["id"], body.lessons)}


@router.get("/{course_id}")
def read_course(course_id: str) -> dict[str, Any]:
    return courses.view(_course(course_id))


@router.post("/{course_id}/map", status_code=202)
def remap(course_id: str) -> dict[str, Any]:
    """Map the syllabus again. Only possible before any lesson is written."""
    _need_ai()
    if any(e.get("lesson_id") for e in _course(course_id)["entries"]):
        raise HTTPException(409, "Lessons have already been written for this course. Change the map by hand, so they keep their place.")
    return _map(course_id, None)


@router.post("/{course_id}/coverage", status_code=202)
def check_coverage(course_id: str) -> dict[str, Any]:
    """Compare the map with the syllabus again, for example after editing it."""
    _need_ai()
    _course(course_id)
    job = jobs.submit("course_coverage", None, {"course_id": course_id})
    return {k: job[k] for k in ("id", "lesson_id", "kind", "status", "error", "result")}


@router.get("/{course_id}/docx")
def course_docx(course_id: str) -> Response:
    """The course plan as a Word file."""
    course = _course(course_id)
    if not course["entries"]:
        raise HTTPException(409, "This course has no lessons yet.")
    paper = {"title": course["title"], "language": course["settings"].get("language") or "en", "content": "", "research": None}
    return Response(
        office.docx(paper, courses.as_markdown(course), sources=False), media_type=WORD,
        headers={"Content-Disposition": f'attachment; filename="{export.slug(course["title"])}-plan.docx"'},
    )


@router.put("/{course_id}")
def change_course(course_id: str, body: CourseChanges) -> dict[str, Any]:
    course = _course(course_id)
    sent = body.model_fields_set
    if "class_id" in sent and not courses.class_exists(body.class_id):
        raise HTTPException(404, "Class not found.")
    if body.entries is not None:
        try:
            courses.edit(course, [e.model_dump() for e in body.entries])
        except courses.CourseError as exc:
            raise HTTPException(422, str(exc)) from exc
    fields = {k: getattr(body, k) for k in ("title", "class_id") if k in sent and (k == "class_id" or getattr(body, k))}
    if fields:
        courses.update(course_id, **fields)
    return read_course(course_id)


@router.delete("/{course_id}", status_code=204)
def delete_course(course_id: str) -> Response:
    if not courses.delete(course_id):
        raise HTTPException(404, "Course not found.")
    return Response(status_code=204)


@router.post("/{course_id}/entries/{entry_id}/lesson", status_code=201)
def start_lesson(course_id: str, entry_id: str, body: StartLesson) -> dict[str, Any]:
    """Start writing one lesson of the course. By default it stops after the plan for review."""
    _need_ai()
    try:
        lesson = courses.start_lesson(_course(course_id), entry_id)
    except courses.CourseError as exc:
        raise HTTPException(422, str(exc)) from exc
    pipeline.start(lesson["id"], ["plan"] if body.review_plan else list(db.STEPS))
    return {"lesson_id": lesson["id"]}
