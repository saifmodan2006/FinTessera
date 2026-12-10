"""Persist short-lived single-use invitations for managed companies."""

import sqlalchemy as sa
from alembic import op

revision = "0013_company_invitations"
down_revision = "0012_organizations"


def upgrade():
    op.create_table(
        "company_invitations",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("username", sa.String(64), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.CheckConstraint("status in ('pending','accepted','revoked')"),
    )


def downgrade():
    op.drop_table("company_invitations")
