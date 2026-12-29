"""Students teaching each other, and the teacher's guess before a quiz."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "swaps",
        sa.Column("quiz_id", sa.Text, sa.ForeignKey("quizzes.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("groups", json_type(), nullable=False),
        sa.Column("started_at", sa.Double, nullable=False),
    )
    op.add_column("responses", sa.Column("again", json_type()))
    op.add_column("quizzes", sa.Column("guess", json_type()))


def downgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_column("guess")
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("again")
    op.drop_table("swaps")
