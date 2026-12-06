"""Track OFX identity and grouped bank matches."""

import sqlalchemy as sa
from alembic import op

revision = "0004_bank_feeds"
down_revision = "0003_payment_allocations"


def upgrade():
    op.create_table(
        "ofx_feeds",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
    )
    op.create_table(
        "bank_grouped_matches",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("journal_id", sa.String(36), primary_key=True),
        sa.Column("reference", sa.String(80), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        sa.ForeignKeyConstraint(["tenant", "reference"], ["bank_rows.tenant", "bank_rows.reference"]),
    )
    op.create_index("ix_bank_grouped_matches_reference", "bank_grouped_matches", ["reference"])


def downgrade():
    op.drop_table("bank_grouped_matches")
    op.drop_table("ofx_feeds")
