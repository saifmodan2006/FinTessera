"""Persist versioned annual and monthly account budgets."""

import sqlalchemy as sa
from alembic import op

revision = "0017_budgets"
down_revision = "0016_cash_flow"


def upgrade():
    op.create_table(
        "budget_versions",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("slug", sa.String(60), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("author", sa.String(80), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("budget_versions")
