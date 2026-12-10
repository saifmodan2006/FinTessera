"""Group existing workspaces without changing ledger or credential keys."""

import sqlalchemy as sa
from alembic import op

revision = "0012_organizations"
down_revision = "0011_bank_match_batches"


def upgrade():
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
    )
    op.create_table(
        "organization_companies",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("organization", sa.String(40), sa.ForeignKey("organizations.id"), nullable=False),
        sa.UniqueConstraint("tenant", "organization"),
    )
    op.create_index("ix_organization_companies_organization", "organization_companies", ["organization"])
    op.create_table(
        "portfolio_read_grants",
        sa.Column("home", sa.String(40), primary_key=True),
        sa.Column("member", sa.String(64), primary_key=True),
        sa.Column("company", sa.String(40), primary_key=True),
        sa.Column("organization", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["home", "member"], ["members.tenant", "members.name"]),
        sa.ForeignKeyConstraint(["home", "organization"],
                                ["organization_companies.tenant", "organization_companies.organization"]),
        sa.ForeignKeyConstraint(["company", "organization"],
                                ["organization_companies.tenant", "organization_companies.organization"]),
        sa.CheckConstraint("home <> company"),
    )
    op.execute("INSERT INTO organizations (id, name) SELECT id, name FROM workspaces WHERE NOT synthetic")
    op.execute("INSERT INTO organization_companies (tenant, organization) "
               "SELECT id, id FROM workspaces WHERE NOT synthetic")


def downgrade():
    op.drop_table("portfolio_read_grants")
    op.drop_table("organization_companies")
    op.drop_table("organizations")
