"""Classes, review quizzes, courses and derived material."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "classes",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("created_at", sa.Double, nullable=False),
    )
    op.create_table(
        "courses",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("syllabus", sa.Text, nullable=False),
        sa.Column("settings", json_type(), nullable=False),
        sa.Column("entries", json_type(), nullable=False),
        sa.Column("class_id", sa.Text),
        sa.Column("created_at", sa.Double, nullable=False),
        sa.Column("updated_at", sa.Double, nullable=False),
    )
    op.create_table(
        "derived",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("lesson_id", sa.Text, sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False, server_default=""),
        sa.Column("slides", json_type()),
        sa.Column("notes", json_type(), nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("created_at", sa.Double, nullable=False),
        sa.UniqueConstraint("lesson_id", "kind", name="derived_once"),
    )
    with op.batch_alter_table("responses") as batch:
        batch.add_column(sa.Column("class_id", sa.Text))
    op.add_column("links", sa.Column("class_id", sa.Text))
    with op.batch_alter_table("quizzes") as batch:
        batch.add_column(sa.Column("class_totals", json_type(), nullable=False, server_default="{}"))
        batch.add_column(sa.Column("kind", sa.Text, nullable=False, server_default="lesson"))
        batch.add_column(sa.Column("class_id", sa.Text))
    with op.batch_alter_table("lessons") as batch:
        batch.add_column(sa.Column("course_id", sa.Text))
        batch.add_column(sa.Column("taught_before", json_type()))


def downgrade() -> None:
    with op.batch_alter_table("lessons") as batch:
        batch.drop_column("taught_before")
        batch.drop_column("course_id")
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_column("class_id")
        batch.drop_column("kind")
        batch.drop_column("class_totals")
    with op.batch_alter_table("links") as batch:
        batch.drop_column("class_id")
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("class_id")
    for table in ("derived", "courses", "classes"):
        op.drop_table(table)
