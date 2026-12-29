"""Database tables. Change them here, then add a migration in backend/migrations/versions."""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()


def json_type() -> sa.types.TypeEngine:
    """JSONB on Postgres, JSON text on SQLite (which is how older databases stored it)."""
    return sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


def lesson_fk() -> sa.Column:
    return sa.Column("lesson_id", sa.Text, sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)


def quiz_fk(**kw) -> sa.Column:
    return sa.Column("quiz_id", sa.Text, sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, **kw)


lessons = sa.Table(
    "lessons", metadata,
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
    sa.Column("id", sa.Text, primary_key=True),
    lesson_fk(),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("args", json_type(), nullable=False),
    sa.Column("status", sa.Text, nullable=False),  # pending, running, done, failed
    sa.Column("error", sa.Text),
    sa.Column("result", json_type()),
    sa.Column("created_at", sa.Double, nullable=False),
    sa.Column("started_at", sa.Double),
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
    sa.Index("responses_quiz", "quiz_id", "sheet_no"),
)

repairs = sa.Table(
    "repairs", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    quiz_fk(index=True),
    sa.Column("misconception_id", sa.Text, nullable=False),
    sa.Column("version_id", sa.Integer, nullable=False),
    sa.Column("applied_at", sa.Double, nullable=False),
)
