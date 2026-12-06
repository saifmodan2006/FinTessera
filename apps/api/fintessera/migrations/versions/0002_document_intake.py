"""Persist document review evidence without retaining raw uploads."""

import sqlalchemy as sa
from alembic import op

revision = "0002_document_intake"
down_revision = "0001_initial"


def upgrade():
    op.create_table(
        "document_reviews",
        sa.Column("tenant", sa.String(40), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("media", sa.String(32), nullable=False),
        sa.Column("extraction", sa.JSON(), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False),
        sa.Column("prepared_run", sa.String(36)),
        sa.UniqueConstraint("tenant", "sha256"),
        sa.ForeignKeyConstraint(["tenant", "prepared_run"], ["runs.tenant", "runs.id"]),
    )


def downgrade():
    op.drop_table("document_reviews")
