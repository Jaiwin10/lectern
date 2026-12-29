"""Lessons and versions. Skips tables that a pre-migration SQLite file already has."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "lessons" not in existing:
        op.create_table(
            "lessons",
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
        )
    if "versions" not in existing:
        op.create_table(
            "versions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("lesson_id", sa.Text, sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("content", sa.Text, nullable=False),
            sa.Column("note", sa.Text, nullable=False),
            sa.Column("author", sa.Text, nullable=False),
            sa.Column("created_at", sa.Double, nullable=False),
        )
        op.create_index("versions_lesson", "versions", ["lesson_id", "id"])


def downgrade() -> None:
    op.drop_table("versions")
    op.drop_table("lessons")
