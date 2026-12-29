"""AI answers kept for a week, so retries don't use up a free allowance."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

<<<<<<<< HEAD:backend/migrations/versions/0007_free_allowances.py
revision = "0007"
========
revision = "0008"
>>>>>>>> origin/claude/learning-loop-design:backend/migrations/versions/0008_free_allowances.py
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_answers",
        sa.Column("key", sa.Text, primary_key=True),
        sa.Column("answer", json_type(), nullable=False),
        sa.Column("created_at", sa.Double, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ai_answers")
