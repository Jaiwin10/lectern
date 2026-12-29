"""Plans, levels, languages, uploads and passage search."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type, vector_type

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

COLUMNS = ("level", "minutes", "language", "country", "plan", "document_ids")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("lessons", sa.Column("level", sa.Text, nullable=False, server_default=""))
    op.add_column("lessons", sa.Column("minutes", sa.Integer, nullable=False, server_default="45"))
    op.add_column("lessons", sa.Column("language", sa.Text, nullable=False, server_default="en"))
    op.add_column("lessons", sa.Column("country", sa.Text, nullable=False, server_default=""))
    op.add_column("lessons", sa.Column("plan", json_type()))
    op.add_column("lessons", sa.Column("document_ids", json_type()))
    with op.batch_alter_table("jobs") as batch:
        batch.alter_column("lesson_id", existing_type=sa.Text, nullable=True)
    op.create_table(
        "documents",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("pages", sa.Integer, nullable=False),
        sa.Column("characters", sa.Integer, nullable=False),
        sa.Column("embedded_with", sa.Text),
        sa.Column("created_at", sa.Double, nullable=False),
    )
    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("document_id", sa.Text, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", vector_type()),
    )
    op.create_index("chunks_document", "chunks", ["document_id", "id"])


def downgrade() -> None:
    op.drop_table("chunks")
    op.drop_table("documents")
    with op.batch_alter_table("lessons") as batch:
        for name in COLUMNS:
            batch.drop_column(name)
