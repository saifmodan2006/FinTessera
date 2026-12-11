"""Reserve Stripe payout and balance transaction IDs within each company."""

import sqlalchemy as sa
from alembic import op

revision = "0023_stripe_payout_sources"
down_revision = "0022_foreign_bank"


def upgrade():
    op.create_table(
        "stripe_payout_sources",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("source", sa.String(84), primary_key=True),
        sa.Column("batch_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "batch_id"], ["bank_match_batches.tenant", "bank_match_batches.id"]),
    )
    op.create_index("ix_stripe_payout_sources_batch_id", "stripe_payout_sources", ["batch_id"])


def downgrade():
    op.drop_index("ix_stripe_payout_sources_batch_id", table_name="stripe_payout_sources")
    op.drop_table("stripe_payout_sources")
