"""Persist claims and evidence for bounded bank reconciliation."""

import sqlalchemy as sa
from alembic import op

revision = "0011_bank_match_batches"
down_revision = "0010_assistant_runs"


def upgrade():
    op.create_table(
        "bank_match_batches",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
    )
    for table, key, width, source in (
        ("bank_match_bank_claims", "reference", 80, "bank_rows.reference"),
        ("bank_match_journal_claims", "journal_id", 36, "journals.id"),
    ):
        op.create_table(
            table,
            sa.Column("tenant", sa.String(40), primary_key=True),
            sa.Column(key, sa.String(width), primary_key=True),
            sa.Column("batch_id", sa.String(36), nullable=False),
            sa.ForeignKeyConstraint(["tenant", key], [source.rsplit(".", 1)[0] + ".tenant", source]),
            sa.ForeignKeyConstraint(["tenant", "batch_id"], ["bank_match_batches.tenant", "bank_match_batches.id"]),
        )
        op.create_index(f"ix_{table}_batch_id", table, ["batch_id"])


def downgrade():
    op.drop_table("bank_match_journal_claims")
    op.drop_table("bank_match_bank_claims")
    op.drop_table("bank_match_batches")
