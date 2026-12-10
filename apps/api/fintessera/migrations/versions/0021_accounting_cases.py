"""Persist versioned accounting exceptions separately from journal approval."""

import sqlalchemy as sa
from alembic import op

revision = "0021_accounting_cases"
down_revision = "0020_inventory"


def upgrade():
    op.create_table(
        "accounting_cases",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(64), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("severity", sa.String(12), nullable=False),
        sa.Column("state", sa.String(18), nullable=False),
        sa.Column("assignee", sa.String(80), nullable=True),
        sa.Column("reviewer", sa.String(80), nullable=True),
        sa.Column("due", sa.Date(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated", sa.BigInteger(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.UniqueConstraint("tenant", "source_key"),
        sa.CheckConstraint("state in ('open','assigned','awaiting_review','resolved')"),
    )
    op.create_index("ix_accounting_cases_queue", "accounting_cases", ["tenant", "state", "due"])


def downgrade():
    op.drop_table("accounting_cases")
