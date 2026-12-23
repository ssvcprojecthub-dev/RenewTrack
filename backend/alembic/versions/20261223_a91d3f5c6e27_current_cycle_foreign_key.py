"""an item's current cycle exists (US-09)

The first migration declares this foreign key inside CREATE TABLE with use_alter, which Alembic
skips, so it was never created. Items that point to a missing cycle get the one marked current.

Revision ID: a91d3f5c6e27
Revises: 7c2e90b41d58
Create Date: 2026-12-23
"""

from alembic import op

revision = "a91d3f5c6e27"
down_revision = "7c2e90b41d58"
branch_labels = None
depends_on = None

NAME = op.f("fk_compliance_items_current_cycle_id_item_cycles")


def upgrade() -> None:
    op.execute(
        "UPDATE compliance_items i SET current_cycle_id ="
        " (SELECT c.id FROM item_cycles c WHERE c.item_id = i.id AND c.is_current)"
        " WHERE current_cycle_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM item_cycles c WHERE c.id = i.current_cycle_id)"
    )
    op.create_foreign_key(NAME, "compliance_items", "item_cycles", ["current_cycle_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint(NAME, "compliance_items", type_="foreignkey")
