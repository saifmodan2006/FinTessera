"""Persist company calendars and a unique effective window per close workflow."""

import sqlalchemy as sa
from alembic import op

revision = "0015_close_schedules"
down_revision = "0014_oidc_sessions"


def upgrade():
    op.add_column("organizations", sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"))
    op.add_column("workflow_schedules", sa.Column("period_options", sa.JSON(), nullable=True))
    op.add_column("workflow_schedules", sa.Column("deadline_seconds", sa.Integer(), nullable=False, server_default="900"))
    op.add_column("workflow_schedules", sa.Column("last_exception", sa.String(140), nullable=True))
    op.add_column("workflow_runs", sa.Column("close_window", sa.JSON(), nullable=True))
    op.add_column("workflow_executions_scheduled", sa.Column("deadline_at", sa.BigInteger(), nullable=True))
    op.create_table(
        "company_calendars",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=True),
        sa.Column("report_start", sa.Date(), nullable=True),
        sa.Column("report_end", sa.Date(), nullable=True),
    )
    op.create_table(
        "scheduled_close_windows",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("slug", sa.String(60), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("period_start", sa.Date(), primary_key=True),
        sa.Column("period_end", sa.Date(), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "run_id"], ["workflow_runs.tenant", "workflow_runs.id"]),
    )


def downgrade():
    op.drop_table("scheduled_close_windows")
    op.drop_table("company_calendars")
    op.drop_column("workflow_executions_scheduled", "deadline_at")
    op.drop_column("workflow_runs", "close_window")
    op.drop_column("workflow_schedules", "last_exception")
    op.drop_column("workflow_schedules", "deadline_seconds")
    op.drop_column("workflow_schedules", "period_options")
    op.drop_column("organizations", "timezone")
