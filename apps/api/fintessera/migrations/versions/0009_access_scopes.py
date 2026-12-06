"""Bind service credentials to narrowly defined permission scopes."""
import sqlalchemy as sa
from alembic import op

revision = "0009_access_scopes"
down_revision = "0008_fx_rates"


def upgrade():
    op.add_column("access_sessions", sa.Column("scope", sa.String(20), nullable=False, server_default="read"))


def downgrade():
    op.drop_column("access_sessions", "scope")
