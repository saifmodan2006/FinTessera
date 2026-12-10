"""Keep original foreign bank amounts beside their approved INR conversions."""

import sqlalchemy as sa
from alembic import op

revision = "0022_foreign_bank"
down_revision = "0021_accounting_cases"


def upgrade():
    op.create_table(
        "foreign_bank_details",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("reference", sa.String(80), primary_key=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "reference"], ["bank_rows.tenant", "bank_rows.reference"]),
    )


def downgrade():
    op.drop_table("foreign_bank_details")
