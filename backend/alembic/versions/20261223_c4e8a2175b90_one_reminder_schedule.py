"""one reminder schedule per organization, with usable days (US-20)

UNIQUE (organization_id, item_id) does not stop two rows whose item_id is NULL.

Revision ID: c4e8a2175b90
Revises: a91d3f5c6e27
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "c4e8a2175b90"
down_revision = "a91d3f5c6e27"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep the schedule that was saved last.
    op.execute(
        "DELETE FROM reminder_rules r USING reminder_rules newer"
        " WHERE r.item_id IS NULL AND newer.item_id IS NULL"
        " AND r.organization_id = newer.organization_id"
        " AND (r.updated_at, r.id) < (newer.updated_at, newer.id)"
    )
    # Days the API no longer accepts. The defaults apply where nothing is left.
    op.execute(
        "UPDATE reminder_rules SET offsets_days = ARRAY("
        "SELECT DISTINCT o FROM unnest(offsets_days) o WHERE o BETWEEN 1 AND 365 ORDER BY o DESC)"
        " WHERE cardinality(offsets_days) = 0 OR NOT (1 <= ALL (offsets_days)"
        " AND 365 >= ALL (offsets_days))"
    )
    op.execute(
        "UPDATE reminder_rules SET offsets_days = '{90,60,30,14,7,1}'"
        " WHERE cardinality(offsets_days) = 0"
    )
    op.create_index(
        "uq_reminder_rules_default",
        "reminder_rules",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("item_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_reminder_rules_default", table_name="reminder_rules")
