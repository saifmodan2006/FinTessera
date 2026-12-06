"""Immutable operator-sourced exchange rates."""
import sqlalchemy as sa
from alembic import op

revision = "0008_fx_rates"
down_revision = "0007_workflow_schedules"


def upgrade():
    op.create_table(
        "fx_rates",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("booked", sa.Date(), primary_key=True),
        sa.Column("currency", sa.String(3), primary_key=True),
        sa.Column("inr_per_unit", sa.String(20), nullable=False),
        sa.Column("source", sa.String(160), nullable=False),
        sa.Column("recorded_by", sa.String(80), nullable=False),
    )


def downgrade():
    op.drop_table("fx_rates")
