"""Track controlled inventory proposals and immutable stock entries."""

import sqlalchemy as sa
from alembic import op

revision = "0020_inventory"
down_revision = "0019_fixed_assets"


def upgrade():
    op.create_table(
        "inventory_products",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("sku", sa.String(40), primary_key=True),
        sa.Column("control", sa.String(20), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.UniqueConstraint("tenant", "control"),
        sa.ForeignKeyConstraint(["tenant", "control"], ["accounts.tenant", "accounts.code"]),
    )
    op.create_table(
        "inventory_warehouses",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("code", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
    )
    op.create_table(
        "inventory_proposals",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("sku", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "run_id"], ["runs.tenant", "runs.id"]),
        sa.ForeignKeyConstraint(["tenant", "sku"], ["inventory_products.tenant", "inventory_products.sku"]),
    )
    op.create_index("ix_inventory_proposals_product", "inventory_proposals", ["tenant", "sku"])
    op.create_table(
        "inventory_entries",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("revision", sa.BigInteger(), primary_key=True),
        sa.Column("sku", sa.String(40), nullable=False),
        sa.Column("warehouse", sa.String(40), nullable=False),
        sa.Column("destination", sa.String(40), nullable=True),
        sa.Column("reference", sa.String(100), nullable=False),
        sa.Column("booked", sa.Date(), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("quantity_delta", sa.BigInteger(), nullable=False),
        sa.Column("value_delta", sa.BigInteger(), nullable=False),
        sa.Column("offset_minor", sa.BigInteger(), nullable=False),
        sa.Column("source_journal", sa.String(36), nullable=True),
        sa.Column("journal_id", sa.String(36), nullable=True),
        sa.Column("reversal_of", sa.String(36), nullable=True),
        sa.UniqueConstraint("tenant", "sku", "reference"),
        sa.UniqueConstraint("tenant", "journal_id"),
        sa.ForeignKeyConstraint(["tenant", "sku"], ["inventory_products.tenant", "inventory_products.sku"]),
        sa.ForeignKeyConstraint(["tenant", "warehouse"], ["inventory_warehouses.tenant", "inventory_warehouses.code"]),
        sa.ForeignKeyConstraint(["tenant", "destination"], ["inventory_warehouses.tenant", "inventory_warehouses.code"]),
        sa.ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        sa.ForeignKeyConstraint(["tenant", "source_journal"], ["journals.tenant", "journals.id"]),
        sa.ForeignKeyConstraint(["tenant", "reversal_of"], ["journals.tenant", "journals.id"]),
    )
    op.create_index("ix_inventory_entries_product_date", "inventory_entries", ["tenant", "sku", "booked"])


def downgrade():
    op.drop_table("inventory_entries")
    op.drop_table("inventory_proposals")
    op.drop_table("inventory_warehouses")
    op.drop_table("inventory_products")
