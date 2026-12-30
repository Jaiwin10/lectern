"""When a running job last said it was alive, so a dead one is noticed in minutes."""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("beat", sa.Double))


def downgrade() -> None:
    op.drop_column("jobs", "beat")
