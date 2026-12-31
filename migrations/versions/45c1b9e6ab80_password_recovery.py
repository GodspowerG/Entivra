"""Separate pending password resets from email verification."""
from alembic import op
import sqlalchemy as sa

revision = "45c1b9e6ab80"
down_revision = "8f47be23a981"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("reset_digest", sa.String(64)))
    op.add_column("users", sa.Column("reset_expires", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("users", "reset_expires")
    op.drop_column("users", "reset_digest")
