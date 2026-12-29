"""Jobs, misunderstandings, quizzes, responses and repairs."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _fk(name: str, target: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Text, sa.ForeignKey(target, ondelete="CASCADE"), nullable=nullable)


def upgrade() -> None:
    op.add_column("lessons", sa.Column("qc_class", json_type()))
    op.add_column("lessons", sa.Column("busy_since", sa.Double))
    op.create_table(
        "jobs",
        sa.Column("id", sa.Text, primary_key=True),
        _fk("lesson_id", "lessons.id"),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("args", json_type(), nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("result", json_type()),
        sa.Column("created_at", sa.Double, nullable=False),
        sa.Column("started_at", sa.Double),
        sa.Column("finished_at", sa.Double),
    )
    op.create_index("jobs_lesson", "jobs", ["lesson_id", "created_at"])
    op.create_table(
        "misconceptions",
        sa.Column("id", sa.Text, primary_key=True),
        _fk("lesson_id", "lessons.id"),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("origin", sa.Text, nullable=False),
        sa.Column("source_id", sa.Text),
        sa.Column("heading", sa.Text, nullable=False, server_default=""),
        sa.Column("excerpt", sa.Text, nullable=False, server_default=""),
    )
    op.create_index("misconceptions_lesson", "misconceptions", ["lesson_id", "position"])
    op.create_table(
        "quizzes",
        sa.Column("id", sa.Text, primary_key=True),
        _fk("lesson_id", "lessons.id"),
        _fk("parent_id", "quizzes.id", nullable=True),
        sa.Column("questions", json_type(), nullable=False),
        sa.Column("misconceptions", json_type(), nullable=False),
        sa.Column("warnings", json_type(), nullable=False),
        sa.Column("excluded", json_type(), nullable=False),
        sa.Column("totals", json_type(), nullable=False),
        sa.Column("same_group", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("version_id", sa.Integer),
        sa.Column("created_at", sa.Double, nullable=False),
        sa.Column("frozen_at", sa.Double),
    )
    op.create_index("quizzes_lesson", "quizzes", ["lesson_id", "created_at"])
    op.create_table(
        "responses",
        sa.Column("id", sa.Text, primary_key=True),
        _fk("quiz_id", "quizzes.id"),
        sa.Column("sheet_no", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("answers", json_type(), nullable=False),
        sa.Column("review", json_type(), nullable=False),
        sa.Column("created_at", sa.Double, nullable=False),
    )
    op.create_index("responses_quiz", "responses", ["quiz_id", "sheet_no"])
    op.create_table(
        "repairs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        _fk("quiz_id", "quizzes.id"),
        sa.Column("misconception_id", sa.Text, nullable=False),
        sa.Column("version_id", sa.Integer, nullable=False),
        sa.Column("applied_at", sa.Double, nullable=False),
    )
    op.create_index("ix_repairs_quiz_id", "repairs", ["quiz_id"])


def downgrade() -> None:
    for table in ("repairs", "responses", "quizzes", "misconceptions", "jobs"):
        op.drop_table(table)
    with op.batch_alter_table("lessons") as batch:
        batch.drop_column("busy_since")
        batch.drop_column("qc_class")
