"""a custom cycle always has its number of days (US-08)

The old check let NULL days through. Such items have no known interval, so they become
one-off: the user already had to enter the new date by hand when renewing them.

Revision ID: 7c2e90b41d58
Revises: 1f45894006bd
Create Date: 2026-12-23
"""

from alembic import op

revision = "7c2e90b41d58"
down_revision = "1f45894006bd"
branch_labels = None
depends_on = None

NAME = op.f("ck_compliance_items_custom_days")


def upgrade() -> None:
    op.execute(
        "UPDATE compliance_items SET cycle_type = 'none', cycle_custom_days = NULL"
        " WHERE cycle_type = 'custom' AND cycle_custom_days IS NULL"
    )
    op.drop_constraint(NAME, "compliance_items", type_="check")
    op.create_check_constraint(
        NAME, "compliance_items", "cycle_type <> 'custom' OR coalesce(cycle_custom_days, 0) > 0"
    )


def downgrade() -> None:
    op.drop_constraint(NAME, "compliance_items", type_="check")
    op.create_check_constraint(
        NAME, "compliance_items", "cycle_type <> 'custom' OR cycle_custom_days > 0"
    )
