"""Add immutable, company-scoped cash flow classification policies."""

import sqlalchemy as sa
from alembic import op

revision = "0016_cash_flow"
down_revision = "0015_close_schedules"


def upgrade():
    op.create_table(
        "cash_flow_policies",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("author", sa.String(80), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("cash_flow_policies")
