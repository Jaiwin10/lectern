"""HTTP routes for the learning loop."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import classes, db, export, jobs, llm, loop_db, memory, quiz, repair, results, scan, sheets, swap
from .config import settings

router = APIRouter(prefix="/api")

MAX_FILES = 100
MAX_BYTES = 20 * 1024 * 1024
Key = Literal["A", "B", "C", "D"]


# ---------------------------------------------------------------- bodies

class Misconception(BaseModel):
    id: str | None = None
    text: str = Field(max_length=2000)
    excerpt: str | None = Field(None, max_length=10_000)


class Misconceptions(BaseModel):
    items: list[Misconception]


class NewQuiz(BaseModel):
    parent_id: str | None = None


class Option(BaseModel):
    key: Key
    text: str = Field(max_length=500)
    correct: bool = False
    misconception_id: str | None = None


class Question(BaseModel):
    text: str = Field(max_length=2000)
    options: list[Option]
    explanation: str = Field("", max_length=2000)


class Questions(BaseModel):
    questions: list[Question]


class Totals(BaseModel):
    totals: dict[str, dict[Literal["A", "B", "C", "D", "blank"], Annotated[int, Field(ge=0, le=5000)]]]


class QuizSettings(BaseModel):
    excluded: list[str] | None = None
    same_group: bool | None = None


class Guess(BaseModel):
    """How often the teacher expects each wrong idea, out of 100 answers."""

    guess: dict[Annotated[str, Field(max_length=40)], Annotated[int, Field(ge=0, le=100)]] = Field(max_length=10)


class Settle(BaseModel):
    question_id: str
    answer: Key | None


class Duplicate(BaseModel):
    keep: bool


class ClassName(BaseModel):
    name: str = Field(max_length=200)


class Move(BaseModel):
    source: str | None = None
    target: str | None = None


# A class id, "none" for answers without a class, or nothing for everyone.
ClassId = Annotated[str | None, Query(max_length=40)]


# ---------------------------------------------------------------- helpers

def _class(class_id: str) -> dict[str, Any]:
    found = classes.get(class_id)
    if found is None:
        raise HTTPException(404, "Class not found.")
    return found


def _target(class_id: str | None) -> str | None:
    """Where new answers go."""
    return None if class_id in (None, classes.NO_CLASS) else _class(class_id)["id"]


def _checked(action: Any) -> Any:
    try:
        return action()
    except jobs.JobError as exc:
        raise HTTPException(422, str(exc)) from exc


def _lesson(lesson_id: str) -> dict[str, Any]:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    return lesson


def _quiz(quiz_id: str, used: bool = False) -> dict[str, Any]:
    found = loop_db.get_quiz(quiz_id)
    if found is None:
        raise HTTPException(404, "Quiz not found.")
    if used and not found["frozen_at"]:
        raise HTTPException(409, "Print or start this quiz before adding answers.")
    return found


def _submit(kind: str, lesson_id: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    if not llm.is_configured():
        raise HTTPException(503, f"No API key is set for {settings.llm_provider}. Add it to .env and restart.")
    try:
        return _job(jobs.submit(kind, lesson_id, args))
    except jobs.Busy as exc:
        raise HTTPException(409, str(exc)) from exc


def _job(job: dict[str, Any]) -> dict[str, Any]:
    return {k: job[k] for k in ("id", "lesson_id", "kind", "status", "error", "result")}


def _misconceptions(lesson: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for m in loop_db.list_misconceptions(lesson["id"]):
        heading, excerpt = quiz.locate(lesson["content"], m["excerpt"])
        out.append({
            **{k: m[k] for k in ("id", "text", "origin", "source_id", "excerpt")},
            "heading": heading or m["heading"], "linked": bool(excerpt),
        })
    return out


# ---------------------------------------------------------------- jobs and misunderstandings

@router.get("/jobs/{job_id}")
def job(job_id: str) -> dict[str, Any]:
    found = jobs.get(job_id)
    if found is None:
        raise HTTPException(404, "Job not found.")
    return _job(found)


@router.get("/lessons/{lesson_id}/loop")
def overview(lesson_id: str) -> dict[str, Any]:
    lesson = _lesson(lesson_id)
    return {"misconceptions": _misconceptions(lesson), "quizzes": loop_db.list_quizzes(lesson_id)}


@router.put("/lessons/{lesson_id}/misconceptions")
def save_misconceptions(lesson_id: str, body: Misconceptions) -> list[dict[str, Any]]:
    lesson = _lesson(lesson_id)
    if db.is_claimed(lesson_id):
        raise HTTPException(409, "Wait for the current step to finish.")
    try:
        quiz.save_misconceptions(lesson, [i.model_dump() for i in body.items])
    except quiz.QuizError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _misconceptions(lesson)


@router.post("/lessons/{lesson_id}/misconceptions/suggest", status_code=202)
def suggest(lesson_id: str) -> dict[str, Any]:
    _lesson(lesson_id)
    return _submit("misconceptions", lesson_id)


# ---------------------------------------------------------------- quizzes

@router.post("/lessons/{lesson_id}/quizzes", status_code=202)
def new_quiz(lesson_id: str, body: NewQuiz) -> dict[str, Any]:
    _lesson(lesson_id)
    return _submit("quiz", lesson_id, {"parent_id": body.parent_id})


@router.get("/quizzes/{quiz_id}")
def read_quiz(quiz_id: str) -> dict[str, Any]:
    return _quiz(quiz_id)


@router.put("/quizzes/{quiz_id}")
def edit_quiz(quiz_id: str, body: Questions) -> dict[str, Any]:
    found = _quiz(quiz_id)
    if found["frozen_at"]:
        raise HTTPException(409, "This quiz has already been used, so it can't change. Make a new one instead.")
    try:
        quiz.edit(found, [q.model_dump() for q in body.questions])
    except quiz.QuizError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _quiz(quiz_id)


@router.delete("/quizzes/{quiz_id}", status_code=204)
def delete_quiz(quiz_id: str) -> Response:
    _quiz(quiz_id)
    loop_db.delete_quiz(quiz_id)
    return Response(status_code=204)


@router.post("/quizzes/{quiz_id}/freeze")
def freeze(quiz_id: str) -> dict[str, Any]:
    quiz.freeze(_quiz(quiz_id))
    return _quiz(quiz_id)


@router.post("/quizzes/{quiz_id}/sheets")
def print_sheets(quiz_id: str, count: int = Query(30, ge=1, le=sheets.MAX_SHEETS)) -> Response:
    """Answer sheets as a PDF. Printing locks the quiz."""
    quiz.freeze(_quiz(quiz_id))
    found = _quiz(quiz_id)  # read after locking, so the paper matches what is stored
    lesson = _lesson(found["lesson_id"])
    title = lesson["title"] if found["kind"] == "lesson" else "Review"
    return Response(
        sheets.build_pdf(title, found, count, lesson["language"]), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{export.slug(title)}-quiz.pdf"'},
    )


@router.put("/quizzes/{quiz_id}/settings")
def change_settings(quiz_id: str, body: QuizSettings, class_id: ClassId = None) -> dict[str, Any]:
    found = _quiz(quiz_id)
    fields = body.model_dump(exclude_none=True)
    if "excluded" in fields:
        known = {q["id"] for q in found["questions"]}
        if not set(fields["excluded"]) <= known:
            raise HTTPException(422, "Unknown question.")
        fields["excluded"] = sorted(set(fields["excluded"]))
    if fields:
        loop_db.update_quiz(quiz_id, **fields)
    return read_results(quiz_id, class_id)


@router.put("/quizzes/{quiz_id}/guess")
def save_guess(quiz_id: str, body: Guess) -> dict[str, Any]:
    """The teacher's prediction. It only means something before the first answer arrives."""
    found = _quiz(quiz_id)
    if not body.guess or not set(body.guess) <= {m["id"] for m in found["misconceptions"]}:
        raise HTTPException(422, "Guess for the wrong ideas in this quiz.")
    if classes.taking(found):
        raise HTTPException(409, "Answers have already come in, so it's too late to guess.")
    loop_db.update_quiz(quiz_id, guess=body.guess)
    return _quiz(quiz_id)


# ---------------------------------------------------------------- answers

@router.post("/quizzes/{quiz_id}/scans")
def upload_scans(quiz_id: str, files: list[UploadFile], class_id: ClassId = None) -> dict[str, Any]:
    """Read photos or scanned PDFs. The files are read in memory and never saved."""
    _quiz(quiz_id, used=True)
    target = _target(class_id)
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"Upload at most {MAX_FILES} files at a time.")
    outcomes = []
    for upload in files:
        name = upload.filename or "photo"
        data = upload.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            outcomes.append({"file": name, "status": "failed", "message": "This file is over 20 MB."})
            continue
        try:
            images = scan.images_from(name, data)
        except scan.ScanError as exc:
            outcomes.append({"file": name, "status": "failed", "message": str(exc)})
            continue
        for page, image in enumerate(images, 1):
            label = f"{name}, page {page}" if len(images) > 1 else name
            outcomes.append({"file": label, **_store(quiz_id, image, target)})
    return {"files": outcomes, "results": read_results(quiz_id, class_id)}


def _store(quiz_id: str, image: Any, class_id: str | None) -> dict[str, Any]:
    try:
        sheet = scan.read_sheet(image, quiz_id)
    except scan.ScanError as exc:
        return {"status": "failed", "message": str(exc)}
    if sheet.quiz_id != quiz_id:
        return {"status": "failed", "message": "This sheet belongs to a different quiz, so it wasn't counted."}
    if not re.fullmatch(r"\d{6}", sheet.sheet_no):
        return {"status": "failed", "message": "The sheet number couldn't be read. Retake the photo."}
    row = loop_db.add_response(quiz_id, sheet.sheet_no, sheet.answers, sheet.review, class_id)
    if row["status"] == "duplicate":
        message = f"Sheet {sheet.sheet_no} was already added. Tell us if it's a repeat photo or a photocopied sheet."
    elif sheet.review:
        n = len(sheet.review)
        message = f"{n} unclear answer{'s' if n > 1 else ''} to check."
    else:
        message = ""
    return {"status": "duplicate" if row["status"] == "duplicate" else "check" if sheet.review else "read", "message": message}


@router.put("/quizzes/{quiz_id}/totals")
def save_totals(quiz_id: str, body: Totals, class_id: ClassId = None) -> dict[str, Any]:
    """Typed counts, for answers that weren't photographed. They add to the scanned sheets."""
    found = _quiz(quiz_id, used=True)
    if not set(body.totals) <= {q["id"] for q in found["questions"]}:
        raise HTTPException(422, "Unknown question.")
    classes.save_totals(quiz_id, _target(class_id), body.totals)
    return read_results(quiz_id, class_id)


@router.post("/quizzes/{quiz_id}/responses/{response_id}/settle")
def settle(quiz_id: str, response_id: str, body: Settle, class_id: ClassId = None) -> dict[str, Any]:
    if not loop_db.settle(response_id, quiz_id, body.question_id, body.answer):
        raise HTTPException(404, "That answer is already settled.")
    return read_results(quiz_id, class_id)


@router.post("/quizzes/{quiz_id}/responses/{response_id}/duplicate")
def decide_duplicate(quiz_id: str, response_id: str, body: Duplicate, class_id: ClassId = None) -> dict[str, Any]:
    """keep=true: a photocopied sheet from another student. keep=false: the same sheet twice."""
    if not loop_db.decide_duplicate(response_id, quiz_id, body.keep):
        raise HTTPException(404, "That sheet is already decided.")
    return read_results(quiz_id, class_id)


@router.delete("/quizzes/{quiz_id}/responses/{response_id}")
def remove_response(quiz_id: str, response_id: str, class_id: ClassId = None) -> dict[str, Any]:
    if not loop_db.delete_response(response_id, quiz_id):
        raise HTTPException(404, "Sheet not found.")
    return read_results(quiz_id, class_id)


# ---------------------------------------------------------------- results

@router.get("/quizzes/{quiz_id}/results")
def read_results(quiz_id: str, class_id: ClassId = None) -> dict[str, Any]:
    """Results for one class, for answers without a class ("none"), or for everyone."""
    if class_id not in (None, classes.NO_CLASS):
        _class(class_id)
    found = _quiz(quiz_id)
    responses, totals = classes.answers(found, class_id)
    analysis = results.analyse(found, results.tally(found, responses, totals))
    lessons: dict[str, dict[str, Any] | None] = {}
    for f in analysis["findings"]:
        source = f.get("lesson_id") or found["lesson_id"]
        if source not in lessons:
            lessons[source] = db.get_lesson(source)
        lesson = lessons[source]
        if lesson is None:  # an earlier lesson in a review quiz may have been deleted since
            f["linked"] = False
            continue
        live = {m["id"]: m for m in loop_db.list_misconceptions(source)}
        heading, excerpt = repair.current_link(lesson["content"], f, live)
        f.update(linked=bool(excerpt), heading=heading or f["heading"], excerpt=excerpt or f["excerpt"])
    if found["kind"] == "review" and found["frozen_at"]:
        before = memory.last_seen(class_id if class_id != classes.NO_CLASS else None, quiz_id, found["frozen_at"])
        for f in analysis["findings"]:
            f["last"] = before.get(f["misconception_id"])
    comparison = None
    if found["parent_id"]:
        first = _quiz(found["parent_id"])
        # One class compared with itself is the same group, whatever the quiz-wide setting says.
        same = found["same_group"] or class_id not in (None, classes.NO_CLASS)
        comparison = results.compare(repair.current_results(first, class_id), analysis, loop_db.repaired_ids(first["id"]), same)
    by_class = []
    for taking in classes.taking(found):
        one = repair.current_results(found, taking)
        by_class.append({
            "class_id": taking, "respondents": one["respondents"], "small_group": one["small_group"],
            "findings": [{k: f[k] for k in ("misconception_id", "text", "choices", "answers", "rate", "flagged")} for f in one["findings"]],
        })
    counted = [r for r in responses if r["status"] == "counted"]
    return {
        "quiz_id": quiz_id,
        "class_id": class_id,
        "classes": by_class,
        **analysis,
        "sheets": sum(1 for r in counted if r["source"] == "sheet"),
        "phones": sum(1 for r in counted if r["source"] == "phone"),
        "totals": totals,
        "excluded": found["excluded"],
        "guess": found["guess"],
        "swap": swap.outcome(found, swap.get(quiz_id), responses),
        "to_settle": [
            {"response_id": r["id"], "sheet_no": r["sheet_no"], "class_id": r["class_id"], "question_id": qid, **item}
            for r in counted for qid, item in sorted(r["review"].items())
        ],
        "duplicates": [
            {"response_id": r["id"], "sheet_no": r["sheet_no"], "class_id": r["class_id"], "answers": r["answers"]}
            for r in responses if r["status"] == "duplicate"
        ],
        "comparison": comparison,
    }


@router.post("/quizzes/{quiz_id}/repair", status_code=202)
def start_repair(quiz_id: str, class_id: ClassId = None, lesson_id: str | None = None) -> dict[str, Any]:
    """`lesson_id` picks the lesson to repair when a review quiz covers several."""
    found = _quiz(quiz_id, used=True)
    target = lesson_id or found["lesson_id"]
    if target not in repair.lessons_of(found):
        raise HTTPException(422, "This quiz doesn't cover that lesson.")
    flagged = [f for f in repair.current_results(found, class_id)["findings"] if f["flagged"] and f.get("lesson_id", target) == target]
    if not flagged:
        raise HTTPException(422, "No misunderstanding was common enough to need a repair.")
    return _submit("repair", target, {"quiz_id": quiz_id, "class_id": class_id})


# ---------------------------------------------------------------- classes and memory

@router.get("/classes")
def list_classes() -> list[dict[str, Any]]:
    return classes.listing()


@router.post("/classes", status_code=201)
def create_class(body: ClassName) -> dict[str, Any]:
    return _checked(lambda: classes.create(body.name))


@router.put("/classes/{class_id}")
def rename_class(class_id: str, body: ClassName) -> dict[str, Any]:
    _class(class_id)
    _checked(lambda: classes.rename(class_id, body.name))
    return _class(class_id)


@router.delete("/classes/{class_id}", status_code=204)
def delete_class(class_id: str) -> Response:
    """The class goes; its answers stay, without a class."""
    if not classes.delete(class_id):
        raise HTTPException(404, "Class not found.")
    return Response(status_code=204)


@router.post("/quizzes/{quiz_id}/move")
def move_answers(quiz_id: str, body: Move) -> dict[str, Any]:
    """Move everything added under one class to another, for a pile uploaded under the wrong one."""
    _quiz(quiz_id)
    classes.move(quiz_id, _target(body.source), _target(body.target))
    return read_results(quiz_id, body.target)


@router.get("/memory")
def read_memory(class_id: ClassId = None) -> dict[str, Any]:
    """What a class has been checked on, how it went each time, and what to check next."""
    if class_id not in (None, classes.NO_CLASS):
        _class(class_id)
    ideas = memory.timeline(class_id)
    return {"ideas": ideas, "due": sum(e["due"] for e in ideas), "can_review": len(ideas) >= quiz.TARGETS}


@router.post("/memory/review", status_code=202)
def new_review(class_id: ClassId = None) -> dict[str, Any]:
    """Write one quiz that checks the three most overdue ideas again."""
    ideas = memory.timeline(class_id)
    if len(ideas) < quiz.TARGETS:
        raise HTTPException(422, f"A review needs {quiz.TARGETS} misunderstandings that this class has been tested on. There are {len(ideas)} so far.")
    due = [e for e in ideas if e["due"]] or ideas
    return _submit("review_quiz", due[0]["lesson_id"], {"class_id": class_id})
