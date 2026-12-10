"""Store operator-approved subject bindings and one-use OIDC login state."""

import sqlalchemy as sa
from alembic import op

revision = "0014_oidc_sessions"
down_revision = "0013_company_invitations"


def upgrade():
    op.create_table(
        "oidc_bindings",
        sa.Column("issuer", sa.String(250), primary_key=True),
        sa.Column("subject", sa.String(255), primary_key=True),
        sa.Column("tenant", sa.String(40), nullable=False),
        sa.Column("username", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "username"], ["members.tenant", "members.name"]),
        sa.UniqueConstraint("issuer", "tenant", "username"),
    )
    op.create_table(
        "oidc_attempts",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("nonce", sa.String(43), nullable=False),
        sa.Column("verifier", sa.String(43), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_oidc_attempts_expires", "oidc_attempts", ["expires"])


def downgrade():
    op.drop_table("oidc_attempts")
    op.drop_table("oidc_bindings")
