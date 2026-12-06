"""Initial accounting schema."""

from alembic import op

revision = "0001_initial"
down_revision = None


def upgrade():
    # This revision owns a frozen copy of the initial table definitions.
    from fintessera.migrations.initial_schema import Base
    Base.metadata.create_all(op.get_bind())


def downgrade():
    from fintessera.migrations.initial_schema import Base
    Base.metadata.drop_all(op.get_bind())
