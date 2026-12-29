"""Quizzes answered on phones."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("responses", sa.Column("source", sa.Text, nullable=False, server_default="sheet"))
    op.create_table(
        "links",
        sa.Column("quiz_id", sa.Text, sa.ForeignKey("quizzes.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("code", sa.Text, nullable=False, unique=True),
        sa.Column("show_answers", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("opened_at", sa.Double, nullable=False),
        sa.Column("closed_at", sa.Double),
    )


def downgrade() -> None:
    op.drop_table("links")
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("source")
