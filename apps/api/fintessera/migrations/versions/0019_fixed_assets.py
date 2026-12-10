"""Store fixed asset policies, registrations and journal links."""

import sqlalchemy as sa
from alembic import op

revision = "0019_fixed_assets"
down_revision = "0018_company_administrators"


def upgrade():
    op.create_table(
        "asset_categories",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("code", sa.String(40), primary_key=True),
        sa.Column("definition", sa.JSON(), nullable=False),
    )
    op.create_table(
        "fixed_assets",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("reference", sa.String(80), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("booked", sa.Date(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.UniqueConstraint("tenant", "reference"),
        sa.ForeignKeyConstraint(["tenant", "category"], ["asset_categories.tenant", "asset_categories.code"]),
    )
    op.create_table(
        "asset_operations",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "run_id"], ["runs.tenant", "runs.id"]),
        sa.ForeignKeyConstraint(["tenant", "asset_id"], ["fixed_assets.tenant", "fixed_assets.id"]),
    )
    op.create_index("ix_asset_operations_asset", "asset_operations", ["tenant", "asset_id"])
    op.create_table(
        "asset_transfers",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("asset_id", sa.String(36), primary_key=True),
        sa.Column("reference", sa.String(80), primary_key=True),
        sa.Column("booked", sa.Date(), nullable=False),
        sa.Column("location", sa.String(120), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "asset_id"], ["fixed_assets.tenant", "fixed_assets.id"]),
    )


def downgrade():
    op.drop_table("asset_transfers")
    op.drop_table("asset_operations")
    op.drop_table("fixed_assets")
    op.drop_table("asset_categories")
