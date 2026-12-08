"""Track position open time and peak price for automatic exits."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    # 0001 builds tables from current metadata, so a fresh database already has these.
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("positions")}
    with op.batch_alter_table("positions") as batch:
        if "opened_at" not in existing:
            batch.add_column(sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))
        if "peak_price" not in existing:
            batch.add_column(sa.Column("peak_price", sa.Numeric(20, 6), nullable=True))


def downgrade():
    with op.batch_alter_table("positions") as batch:
        batch.drop_column("peak_price")
        batch.drop_column("opened_at")
