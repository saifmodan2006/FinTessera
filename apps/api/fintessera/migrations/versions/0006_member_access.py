"""Operator-enrolled member access and revocable sessions."""
import sqlalchemy as sa
from alembic import op

revision = "0006_member_access"
down_revision = "0005_workflow_runs"


def upgrade():
    op.create_table(
        "members",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("name", sa.String(64), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("verifier", sa.String(160), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("role in ('accountant','approver','reviewer','administrator','developer')"),
    )
    op.create_table(
        "access_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("tenant", sa.String(40), nullable=False),
        sa.Column("member", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("revoked_at", sa.BigInteger()),
        sa.ForeignKeyConstraint(["tenant", "member"], ["members.tenant", "members.name"]),
        sa.CheckConstraint("kind in ('browser','api')"),
    )
    op.create_index("ix_access_sessions_expires", "access_sessions", ["expires"])


def downgrade():
    op.drop_table("access_sessions")
    op.drop_table("members")
