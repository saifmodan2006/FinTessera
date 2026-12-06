"""Workflow schedules and recoverable executions."""
import sqlalchemy as sa
from alembic import op

revision = "0007_workflow_schedules"
down_revision = "0006_member_access"


def upgrade():
    op.create_table(
        "workflow_schedules",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("every_seconds", sa.Integer(), nullable=False),
        sa.Column("next_due", sa.BigInteger(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_run", sa.String(36)),
        sa.ForeignKeyConstraint(["tenant", "slug", "version"], ["workflow_versions.tenant", "workflow_versions.slug", "workflow_versions.version"]),
        sa.ForeignKeyConstraint(["tenant", "last_run"], ["workflow_runs.tenant", "workflow_runs.id"]),
    )
    op.create_index("ix_workflow_schedules_next_due", "workflow_schedules", ["next_due"])
    op.create_table(
        "workflow_executions_scheduled",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("schedule_id", sa.String(36), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("retry_after", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "run_id"], ["workflow_runs.tenant", "workflow_runs.id"]),
        sa.ForeignKeyConstraint(["tenant", "schedule_id"], ["workflow_schedules.tenant", "workflow_schedules.id"]),
    )


def downgrade():
    op.drop_table("workflow_executions_scheduled")
    op.drop_table("workflow_schedules")
