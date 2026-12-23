"""who is working on an overdue renewal (US-23)

Revision ID: e2b90c6d4f17
Revises: d15f7a3e8c42
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "e2b90c6d4f17"
down_revision = "d15f7a3e8c42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("item_cycles", sa.Column("acknowledged_at", sa.DateTime(timezone=True)))
    op.add_column("item_cycles", sa.Column("acknowledged_by", sa.UUID()))
    op.create_foreign_key(
        op.f("fk_item_cycles_acknowledged_by_users"),
        "item_cycles",
        "users",
        ["acknowledged_by"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_item_cycles_acknowledged_by_users"), "item_cycles", type_="foreignkey"
    )
    op.drop_column("item_cycles", "acknowledged_by")
    op.drop_column("item_cycles", "acknowledged_at")
