"""Versioned workflow definitions and execution checkpoints."""

import sqlalchemy as sa
from alembic import op

revision = "0005_workflow_runs"
down_revision = "0004_bank_feeds"


def upgrade():
    op.create_table(
        "workflow_versions",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("slug", sa.String(60), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("definition", sa.JSON(), nullable=False),
    )
    op.create_table(
        "workflow_runs",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("checkpoint", sa.Integer(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("updated", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant", "slug", "version"], ["workflow_versions.tenant", "workflow_versions.slug", "workflow_versions.version"]),
    )


def downgrade():
    op.drop_table("workflow_runs")
    op.drop_table("workflow_versions")
