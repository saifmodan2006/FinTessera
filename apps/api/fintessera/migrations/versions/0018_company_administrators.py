"""Bind delegated administration to a managed organization, separate from books."""

import sqlalchemy as sa
from alembic import op

revision = "0018_company_administrators"
down_revision = "0017_budgets"


def upgrade():
    op.create_table(
        "organization_administrators",
        sa.Column("home", sa.String(40), primary_key=True),
        sa.Column("member", sa.String(64), primary_key=True),
        sa.Column("organization", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["home", "member"], ["members.tenant", "members.name"]),
        sa.ForeignKeyConstraint(["home", "organization"],
                                ["organization_companies.tenant", "organization_companies.organization"]),
    )


def downgrade():
    op.drop_table("organization_administrators")
