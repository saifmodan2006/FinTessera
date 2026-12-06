"""Persist owner-scoped assistant requests, execution plans and results."""
import sqlalchemy as sa
from alembic import op

revision = "0010_assistant_runs"
down_revision = "0009_access_scopes"


def upgrade():
    op.create_table(
        "assistant_runs",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("request", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("created", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_assistant_runs_owner", "assistant_runs", ["tenant", "owner", "created"])


def downgrade():
    op.drop_table("assistant_runs")
