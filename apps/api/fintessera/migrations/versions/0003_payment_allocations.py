"""Add approved payment links to posted invoices."""

import sqlalchemy as sa
from alembic import op

revision = "0003_payment_allocations"
down_revision = "0002_document_intake"


def upgrade():
    op.create_table(
        "payment_allocations",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("payment_run", sa.String(36), primary_key=True),
        sa.Column("invoice_run", sa.String(36), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "payment_run"], ["runs.tenant", "runs.id"]),
        sa.ForeignKeyConstraint(["tenant", "invoice_run"], ["runs.tenant", "runs.id"]),
        sa.CheckConstraint("amount > 0"),
    )
    op.create_index("ix_allocation_invoice", "payment_allocations", ["tenant", "invoice_run"])


def downgrade():
    op.drop_table("payment_allocations")
