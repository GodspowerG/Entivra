"""Track active logins for individual revocation."""
from alembic import op
import sqlalchemy as sa

revision = "b239a550f108"
down_revision = "45c1b9e6ab80"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("device", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("user_id", "expires_at"):
        op.create_index("ix_login_sessions_" + column, "login_sessions", [column])


def downgrade():
    op.drop_table("login_sessions")
