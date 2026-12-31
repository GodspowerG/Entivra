"""Store verification status and a short-lived challenge."""
from alembic import op
import sqlalchemy as sa

revision = "8f47be23a981"
down_revision = "13ae84c9d521"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("verification_digest", sa.String(64)))
    op.add_column("users", sa.Column("verification_expires", sa.DateTime(timezone=True)))


def downgrade():
    for name in ("verification_expires", "verification_digest", "email_verified_at"):
        op.drop_column("users", name)
