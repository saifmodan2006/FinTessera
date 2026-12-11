"""Record the exact selected Google Drive version linked to its document review."""

from alembic import op
import sqlalchemy as sa

revision = "0024_drive_imports"
down_revision = "0023_stripe_payout_sources"


def upgrade():
    op.create_table(
        "drive_document_imports",
        sa.Column("tenant", sa.String(40), primary_key=True),
        sa.Column("file_id", sa.String(120), primary_key=True),
        sa.Column("version", sa.String(20), primary_key=True),
        sa.Column("review_id", sa.String(36), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("modified", sa.String(40), nullable=False),
        sa.Column("imported_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["tenant", "review_id"], ["document_reviews.tenant", "document_reviews.id"]),
    )


def downgrade():
    op.drop_table("drive_document_imports")

