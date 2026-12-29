"""Material a lesson makes by itself, so one search gives a teacher the whole set."""
import sqlalchemy as sa
from alembic import op

from app.schema import json_type

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("also", json_type()))


def downgrade() -> None:
    op.drop_column("lessons", "also")
