"""Record the last successful source collection separately from the last check."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("sources", sa.Column("last_collected_at", sa.DateTime()))


def downgrade():
    op.drop_column("sources", "last_collected_at")
