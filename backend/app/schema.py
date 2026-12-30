"""Database tables. Change them here, then add a migration in backend/migrations/versions."""

from __future__ import annotations

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
EMBEDDING_SIZE = 768


def json_type() -> sa.types.TypeEngine:
    """JSONB on Postgres, JSON text on SQLite (which is how older databases stored it)."""
    return sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


def vector_type() -> sa.types.TypeEngine:
    """pgvector on Postgres; plain numbers on SQLite, where documents.py compares them itself."""
    return sa.JSON(none_as_null=True).with_variant(Vector(EMBEDDING_SIZE), "postgresql")


def owner_column() -> sa.Column:
    """The teacher this belongs to. Empty when Lectern runs without accounts."""
    return sa.Column("owner_id", sa.Text)


def lesson_fk() -> sa.Column:
    return sa.Column("lesson_id", sa.Text, sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)


def quiz_fk(**kw) -> sa.Column:
    return sa.Column("quiz_id", sa.Text, sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, **kw)


lessons = sa.Table(
    "lessons", metadata,
    owner_column(),
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("objective", sa.Text, nullable=False),
    sa.Column("audience", sa.Text, nullable=False, server_default=""),
    sa.Column("content", sa.Text, nullable=False, server_default=""),
    sa.Column("research", json_type()),
    sa.Column("qc_facts", json_type()),
    sa.Column("qc_teaching", json_type()),
    sa.Column("steps", json_type(), nullable=False),
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("updated_at", sa.Double, nullable=False),
    sa.Column("qc_class", json_type()),      # repairs suggested by quiz results
    sa.Column("busy_since", sa.Double),      # set while a job is working on the lesson
    sa.Column("level", sa.Text, nullable=False, server_default=""),
    sa.Column("minutes", sa.Integer, nullable=False, server_default="45"),
    sa.Column("language", sa.Text, nullable=False, server_default="en"),
    sa.Column("country", sa.Text, nullable=False, server_default=""),
    sa.Column("plan", json_type()),
    sa.Column("document_ids", json_type()),  # the teacher's own material used for this lesson
    sa.Column("course_id", sa.Text),
    sa.Column("also", json_type()),          # material to make by itself once the lesson is checked, as kinds in `derived`
    sa.Column("taught_before", json_type()),  # what the course covered earlier, and what is still weak
)

versions = sa.Table(
    "versions", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    lesson_fk(),
    sa.Column("content", sa.Text, nullable=False),
    sa.Column("note", sa.Text, nullable=False),
    sa.Column("author", sa.Text, nullable=False),
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Index("versions_lesson", "lesson_id", "id"),
)

jobs = sa.Table(
    "jobs", metadata,
    owner_column(),
    sa.Column("id", sa.Text, primary_key=True),
    # Empty for work that isn't about one lesson, such as indexing an upload.
    sa.Column("lesson_id", sa.Text, sa.ForeignKey("lessons.id", ondelete="CASCADE")),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("args", json_type(), nullable=False),
    sa.Column("status", sa.Text, nullable=False),  # pending, running, done, failed
    sa.Column("error", sa.Text),
    sa.Column("result", json_type()),
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("started_at", sa.Double),
    sa.Column("beat", sa.Double),            # a running job writes the time here every few seconds
    sa.Column("finished_at", sa.Double),
    sa.Index("jobs_lesson", "lesson_id", "created_at"),
)

misconceptions = sa.Table(
    "misconceptions", metadata,
    sa.Column("id", sa.Text, primary_key=True),
    lesson_fk(),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("text", sa.Text, nullable=False),
    sa.Column("origin", sa.Text, nullable=False),  # teacher, source, ai
    sa.Column("source_id", sa.Text),
    sa.Column("heading", sa.Text, nullable=False, server_default=""),
    sa.Column("excerpt", sa.Text, nullable=False, server_default=""),
    sa.Index("misconceptions_lesson", "lesson_id", "position"),
)

quizzes = sa.Table(
    "quizzes", metadata,
    sa.Column("id", sa.Text, primary_key=True),
    lesson_fk(),
    sa.Column("parent_id", sa.Text, sa.ForeignKey("quizzes.id", ondelete="CASCADE")),
    sa.Column("questions", json_type(), nullable=False),
    # Copies of the misunderstandings as they were, so later edits don't rewrite old results.
    sa.Column("misconceptions", json_type(), nullable=False),
    sa.Column("warnings", json_type(), nullable=False),  # [{"question_id", "note"}] from the quiz checker
    sa.Column("excluded", json_type(), nullable=False),  # question ids the teacher called confusing
    sa.Column("totals", json_type(), nullable=False),    # typed counts per question
    sa.Column("same_group", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.Column("version_id", sa.Integer),                 # lesson version that was taught
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("frozen_at", sa.Double),
    sa.Column("guess", json_type()),  # {"M1": 30}: how often the teacher expected each idea, in percent
    sa.Column("class_totals", json_type(), nullable=False, server_default="{}"),  # typed counts by class id
    sa.Column("kind", sa.Text, nullable=False, server_default="lesson"),          # lesson, or review across lessons
    sa.Column("class_id", sa.Text),                                               # the class a review quiz was made for
    sa.Index("quizzes_lesson", "lesson_id", "created_at"),
)

responses = sa.Table(
    "responses", metadata,
    sa.Column("id", sa.Text, primary_key=True),
    quiz_fk(),
    sa.Column("sheet_no", sa.Text, nullable=False),
    sa.Column("status", sa.Text, nullable=False),        # counted, duplicate
    sa.Column("answers", json_type(), nullable=False),   # {"Q1": "A" or null}; unsettled ones are absent
    sa.Column("review", json_type(), nullable=False),    # {"Q2": {"marks": [...], "crop": "data:..."}}
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("class_id", sa.Text),
    sa.Column("source", sa.Text, nullable=False, server_default="sheet"),  # sheet, phone
    sa.Column("again", json_type()),  # {"Q3": "A"} after a partner explained it
    sa.Index("responses_quiz", "quiz_id", "sheet_no"),
)

# A quiz opened for phones. Students type the code or scan it.
links = sa.Table(
    "links", metadata,
    quiz_fk(primary_key=True),
    sa.Column("code", sa.Text, nullable=False, unique=True),
    sa.Column("show_answers", sa.Boolean, nullable=False, server_default=sa.false()),  # before the quiz closes
    sa.Column("opened_at", sa.Double, nullable=False),
    sa.Column("closed_at", sa.Double),
    sa.Column("class_id", sa.Text),  # where answers sent now are filed
)

# Students explaining questions to each other after a quiz on phones.
swaps = sa.Table(
    "swaps", metadata,
    quiz_fk(primary_key=True),
    sa.Column("state", sa.Text, nullable=False),    # talk, again, done
    sa.Column("groups", json_type(), nullable=False),
    sa.Column("started_at", sa.Double, nullable=False),
)

repairs = sa.Table(
    "repairs", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    quiz_fk(index=True),
    sa.Column("misconception_id", sa.Text, nullable=False),
    sa.Column("version_id", sa.Integer, nullable=False),
    sa.Column("applied_at", sa.Double, nullable=False),
)

documents = sa.Table(
    "documents", metadata,
    owner_column(),
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("pages", sa.Integer, nullable=False),
    sa.Column("characters", sa.Integer, nullable=False),
    sa.Column("embedded_with", sa.Text),  # model name once meaning-based search is ready
    sa.Column("created_at", sa.Double, nullable=False),
)

chunks = sa.Table(
    "chunks", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("document_id", sa.Text, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
    sa.Column("page", sa.Integer, nullable=False),
    sa.Column("text", sa.Text, nullable=False),
    sa.Column("embedding", vector_type()),
    sa.Index("chunks_document", "document_id", "id"),
)

classes = sa.Table(
    "classes", metadata,
    owner_column(),
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("created_at", sa.Double, nullable=False),
)

courses = sa.Table(
    "courses", metadata,
    owner_column(),
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("syllabus", sa.Text, nullable=False),
    sa.Column("settings", json_type(), nullable=False),  # level, minutes, language, country, document_ids
    sa.Column("entries", json_type(), nullable=False),   # [{id, title, objective, needs: [ids], lesson_id}]
    sa.Column("class_id", sa.Text),
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("updated_at", sa.Double, nullable=False),
)

derived = sa.Table(
    "derived", metadata,
    sa.Column("id", sa.Text, primary_key=True),
    lesson_fk(),
    sa.Column("kind", sa.Text, nullable=False),          # support, stretch, notes, worksheet, slides
    sa.Column("content", sa.Text, nullable=False, server_default=""),
    sa.Column("slides", json_type()),
    sa.Column("notes", json_type(), nullable=False),     # differences from the lesson the teacher should look at
    sa.Column("content_hash", sa.Text, nullable=False),  # the lesson text it was made from
    sa.Column("created_at", sa.Double, nullable=False),
    sa.UniqueConstraint("lesson_id", "kind", name="derived_once"),
)

ai_answers = sa.Table(
    "ai_answers", metadata,
    sa.Column("key", sa.Text, primary_key=True),
    sa.Column("answer", json_type(), nullable=False),
    sa.Column("created_at", sa.Double, nullable=False),
)

users = sa.Table(
    "users", metadata,
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("google_id", sa.Text, nullable=False, unique=True),
    sa.Column("email", sa.Text, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("picture", sa.Text, nullable=False, server_default=""),
    sa.Column("created_at", sa.Double, nullable=False),
)

sessions = sa.Table(
    "sessions", metadata,
    sa.Column("token_hash", sa.Text, primary_key=True),
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    sa.Column("expires_at", sa.Double, nullable=False),
)

for _table in (lessons, classes, courses, documents, jobs):
    sa.Index(f"{_table.name}_owner", _table.c.owner_id)
