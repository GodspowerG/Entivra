"""Invalidate existing sessions on password changes."""
from alembic import op
import sqlalchemy as sa

revision = "13ae84c9d521"
down_revision = "e82070b59662"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("users", "session_version")
