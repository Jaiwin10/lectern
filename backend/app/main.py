"""HTTP API. Also serves the built frontend, so one process runs the whole tool."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (
    accounts, answers, checks, course_api, db, derived, documents, export, jobs, library_api, llm, locale_data, loop_api, loop_db, pdf_api, phones, pipeline, privacy, student, subject, timing,
)
from .config import ROOT, settings
from .scripts import count_words, has_han

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    stop = threading.Event()
    _tidy(startup=True)
    threading.Thread(target=_tidy_often, args=(stop,), daemon=True).start()
    student.resume()
    yield
    stop.set()
    student.stop()


def _tidy(startup: bool = False) -> None:
    """Clear work that was cut off and old pictures, and continue lessons that waited for a free allowance."""
    threads_restarted = startup and settings.job_backend == "thread"
    pipeline.carry_on(db.mark_interrupted(everything=threads_restarted))
    loop_db.purge_crops()
    answers.purge()
    pipeline.resume_waiting()
    documents.resume_indexing()


def _tidy_often(stop: threading.Event) -> None:
    minutes = 0
    while not stop.wait(60):
        minutes += 1
        try:
            # Dead work is looked for every minute, because a teacher may be watching it. The rest can wait.
            pipeline.carry_on(db.mark_interrupted()) if minutes % 10 else _tidy()
            jobs.deliver_again()
        except Exception:
            logging.getLogger("lectern").exception("tidy-up failed")


app = FastAPI(title="Lectern", lifespan=lifespan)
app.add_middleware(accounts.Gate)
app.include_router(accounts.router)
app.include_router(loop_api.router)
app.include_router(pdf_api.router)
app.include_router(phones.teacher)
app.include_router(library_api.router)
app.include_router(course_api.router)
app.include_router(privacy.router)

LAYERS = {"facts": "qc_facts", "teaching": "qc_teaching", "class": "qc_class"}


# ---------------------------------------------------------------- helpers

def _load(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    return lesson


def _serialise(lesson: dict[str, Any]) -> dict[str, Any]:
    current = pipeline.content_hash(lesson["content"])
    for layer in LAYERS.values():
        report = lesson.get(layer)
        if not report:
            continue
        report["stale"] = report.get("content_hash") != current
        for issue in report["issues"]:
            issue["applicable"] = (
                issue["fix"]["type"] != "none" and (issue.get("check") or {}).get("ok") is not False and checks.find_span(lesson["content"], issue["excerpt"]) is not None
            )
    lesson["timing"] = timing.of(lesson) if lesson["content"] else None
    # From the same read as the steps. Asking again could say "finished" beside steps that were still waiting.
    lesson["busy"] = db.claimed(lesson.pop("busy_since", None))
    lesson.pop("owner_id", None)
    lesson["version_count"] = db.count_versions(lesson["id"])
    return lesson


def _layer(name: str) -> str:
    if name not in LAYERS:
        raise HTTPException(404, "Unknown review layer.")
    return LAYERS[name]


# ---------------------------------------------------------------- models

class NewLesson(BaseModel):
    title: str = ""
    objective: str = ""
    audience: str = ""
    level: str = ""
    minutes: int = 45
    language: str = "en"
    country: str = ""
    document_ids: list[str] = []
    also: list[str] = []  # material to make once the lesson is checked: slides, worksheet, notes, support, stretch
    # True stops after the plan, so the teacher can change it before anything is written.
    review_plan: bool = False
    # True once Lectern has asked which subject the topic is for, so it never asks twice.
    any_subject: bool = False


class SaveContent(BaseModel):
    content: str
    note: str = ""


class RunStep(BaseModel):
    step: str
    accept_thin: bool = False  # go on although few reliable sources were found


# ---------------------------------------------------------------- routes

@app.get("/api/health")
def health() -> dict[str, str]:
    """For load balancers: 200 only when the database, and the queue if used, answer."""
    try:
        db.ping()
        if settings.job_backend == "celery":
            import redis
            redis.Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2).ping()
    except Exception as exc:
        logging.getLogger("lectern").warning("health check failed: %s", exc)
        raise HTTPException(503, "Lectern can't reach its database or queue.") from exc
    return {"status": "ok"}


@app.get("/api/status")
def status() -> dict[str, Any]:
    return {
        "llm": llm.describe(),
        "research": {
            "web": ("Tavily, " if settings.tavily_api_key else "") + "Wikipedia, OpenAlex, ERIC, MDN"
            + ("" if settings.tavily_api_key else " (add TAVILY_API_KEY for full web search)"),
            "videos": "YouTube Data API" if settings.google_api_key else "YouTube search + oEmbed check",
            "books_provider": "Google Books" if settings.google_api_key else "Open Library",
        },
        "levels": [{"id": k, "label": v["label"]} for k, v in locale_data.LEVELS.items()],
        "languages": [{"id": k, "name": v["name"]} for k, v in locale_data.LANGUAGES.items()],
    }


@app.get("/api/lessons")
def lessons() -> list[dict[str, Any]]:
    return db.list_lessons()


@app.post("/api/lessons", status_code=201)
def create(body: NewLesson) -> dict[str, Any]:
    title, objective = body.title.strip(), body.objective.strip()
    problems = {}
    if not title:
        problems["title"] = "Type a topic."
    elif len(title) < (1 if has_han(title) else 2) or len(title) > 150:  # "pi", "AI" and "Go" are real topics
        problems["title"] = "Keep the topic between 2 and 150 characters."
    # Without an objective, the plan chooses one that suits the topic.
    if objective and count_words(objective) < 4:
        problems["objective"] = "Write the objective as a full sentence, e.g. 'Explain … and distinguish …'."
    elif len(objective) > 600:
        problems["objective"] = "Keep the objective under 600 characters."
    if body.level and body.level not in locale_data.LEVELS:
        problems["level"] = "Choose a level from the list."
    if not 20 <= body.minutes <= 120:
        problems["minutes"] = "Choose a length from 20 to 120 minutes."
    if body.language not in locale_data.LANGUAGES:
        problems["language"] = "Choose a language from the list."
    also = [k for k in derived.PROMPTS if k in body.also]
    if len(also) != len(set(body.also)):
        problems["also"] = "Choose the material from the list."
    ids = list(dict.fromkeys(body.document_ids))
    if len(ids) > 20 or len(documents.existing(ids)) != len(ids):
        problems["document_ids"] = "One of the uploaded files is no longer available."
    if problems:
        raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": problems})
    if not llm.is_configured():
        raise HTTPException(503, f"No API key is set for {settings.llm_provider}. Add it to .env and restart.")
    # An objective or the teacher's own files already show which subject is meant.
    if not (objective or ids or body.any_subject) and (ask := subject.question(title, body.audience.strip())):
        raise HTTPException(422, {"message": ask, "fields": {"subject": ask}})
    lesson = db.create_lesson(
        title, objective, body.audience.strip()[:200], level=body.level, minutes=body.minutes, language=body.language,
        country=" ".join(body.country.split())[:80], document_ids=ids, also=also,
    )
    pipeline.start(lesson["id"], ["plan"] if body.review_plan else pipeline.all_steps(lesson))
    return _serialise(db.get_lesson(lesson["id"]))  # type: ignore[arg-type]


@app.get("/api/lessons/{lesson_id}")
def read(lesson_id: str) -> dict[str, Any]:
    return _serialise(_load(lesson_id))


@app.delete("/api/lessons/{lesson_id}", status_code=204)
def delete(lesson_id: str) -> Response:
    _load(lesson_id)
    if pipeline.is_busy(lesson_id):
        raise HTTPException(409, "Wait for the current step to finish before deleting.")
    db.delete_lesson(lesson_id)
    return Response(status_code=204)


@app.put("/api/lessons/{lesson_id}/content")
def save(lesson_id: str, body: SaveContent) -> dict[str, Any]:
    lesson = _load(lesson_id)
    if not body.content.strip():
        raise HTTPException(422, "The lesson is empty. Nothing was saved.")
    if body.content != lesson["content"]:
        db.save_content(lesson_id, body.content, body.note.strip() or "Instructor edit", "instructor")
    return _serialise(_load(lesson_id))


@app.post("/api/lessons/{lesson_id}/run")
def run(lesson_id: str, body: RunStep) -> dict[str, Any]:
    lesson = _load(lesson_id)
    if body.step not in lesson["steps"] and body.step not in db.STEPS:
        raise HTTPException(422, "Unknown step.")
    if not llm.is_configured():
        raise HTTPException(503, f"No API key is set for {settings.llm_provider}. Add it to .env and restart.")
    if body.accept_thin and lesson.get("plan") and not pipeline.is_busy(lesson_id):
        db.update_lesson(lesson_id, plan={**lesson["plan"], "accept_thin": True})
        lesson = _load(lesson_id)
    if not pipeline.start(lesson_id, pipeline.plan_for(lesson, body.step)):
        raise HTTPException(409, "A step is already running for this lesson.")
    return _serialise(_load(lesson_id))


@app.post("/api/lessons/{lesson_id}/qc/{layer}/issues/{issue_id}/{action}")
def issue_action(lesson_id: str, layer: str, issue_id: str, action: str) -> dict[str, Any]:
    field = _layer(layer)
    _load(lesson_id)
    if pipeline.is_busy(lesson_id):
        raise HTTPException(409, "Wait for the current step to finish.")
    try:
        if action == "apply":
            pipeline.apply_issue(lesson_id, field, issue_id, use_ai=False)
        elif action == "apply-ai":
            pipeline.apply_issue(lesson_id, field, issue_id, use_ai=True)
        elif action in ("dismiss", "reopen"):
            pipeline.set_issue_status(lesson_id, field, issue_id, "dismissed" if action == "dismiss" else "open")
        else:
            raise HTTPException(404, "Unknown action.")
    except (pipeline.FixError, llm.LLMError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return _serialise(_load(lesson_id))


@app.get("/api/lessons/{lesson_id}/versions")
def versions(lesson_id: str) -> list[dict[str, Any]]:
    _load(lesson_id)
    return db.list_versions(lesson_id)


@app.get("/api/lessons/{lesson_id}/versions/{version_id}")
def version(lesson_id: str, version_id: int) -> dict[str, Any]:
    v = db.get_version(lesson_id, version_id)
    if v is None:
        raise HTTPException(404, "Version not found.")
    return v


@app.post("/api/lessons/{lesson_id}/versions/{version_id}/restore")
def restore(lesson_id: str, version_id: int) -> dict[str, Any]:
    _load(lesson_id)
    v = db.get_version(lesson_id, version_id)
    if v is None:
        raise HTTPException(404, "Version not found.")
    db.save_content(lesson_id, v["content"], f"Restored version {version_id}", "instructor")
    return _serialise(_load(lesson_id))


# ---------------------------------------------------------------- export

@app.get("/api/lessons/{lesson_id}/export/{kind}")
def export_file(lesson_id: str, kind: str) -> Response:
    lesson = _load(lesson_id)
    if not lesson["content"] and kind != "bundle":
        raise HTTPException(409, "There is no lesson text to export yet.")
    name = export.slug(lesson["title"])
    files = {
        "lesson.md": (lambda: export.lesson_md(lesson), "text/markdown", f"{name}.md"),
        "qc1.md": (lambda: export.qc_facts_md(lesson), "text/markdown", f"{name}-qc1-factual-accuracy.md"),
        "qc2.md": (lambda: export.qc_teaching_md(lesson), "text/markdown", f"{name}-qc2-instructional-quality.md"),
        "references.md": (lambda: export.references_md(lesson), "text/markdown", f"{name}-references.md"),
    }
    if kind == "lesson.html":
        return HTMLResponse(export.lesson_html(lesson))
    if kind == "bundle":
        return Response(
            export.bundle(lesson),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
        )
    if kind not in files:
        raise HTTPException(404, "Unknown export.")
    build, media, filename = files[kind]
    return PlainTextResponse(
        build(), media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


# ---------------------------------------------------------------- frontend

DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        target = DIST / path
        if path and target.is_file() and Path(target).resolve().is_relative_to(DIST.resolve()):
            return FileResponse(target)
        return FileResponse(DIST / "index.html")
