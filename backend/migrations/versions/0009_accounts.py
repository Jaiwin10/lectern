"""Google sign-in: people, their sessions, and who owns what."""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

OWNED = ("lessons", "classes", "courses", "documents", "jobs")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("google_id", sa.Text, nullable=False, unique=True),
        sa.Column("email", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("picture", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.Double, nullable=False),
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.Text, primary_key=True),
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.Double, nullable=False),
    )
    for table in OWNED:
        op.add_column(table, sa.Column("owner_id", sa.Text))
        op.create_index(f"{table}_owner", table, ["owner_id"])


def downgrade() -> None:
    for table in OWNED:
        op.drop_index(f"{table}_owner", table)
        with op.batch_alter_table(table) as batch:
            batch.drop_column("owner_id")
    op.drop_table("sessions")
    op.drop_table("users")
