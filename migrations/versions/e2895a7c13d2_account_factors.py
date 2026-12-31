"""Optional authenticator enrollment and single-use backup codes."""
from alembic import op
import sqlalchemy as sa

revision = "e2895a7c13d2"
down_revision = "b239a550f108"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("factor_secret", sa.Text()))
    op.add_column("users", sa.Column("factor_counter", sa.Integer()))
    op.add_column("users", sa.Column("backup_digests", sa.Text()))


def downgrade():
    for column in ("backup_digests", "factor_counter", "factor_secret"):
        op.drop_column("users", column)
