"""kind of notification, and an index for the inbox (US-22)

Revision ID: d15f7a3e8c42
Revises: c4e8a2175b90
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "d15f7a3e8c42"
down_revision = "c4e8a2175b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Until now, only emails that could not be delivered made a notification.
    op.add_column(
        "notifications",
        sa.Column("kind", sa.String(30), nullable=False, server_default="undeliverable"),
    )
    op.alter_column("notifications", "kind", server_default=None)
    op.create_index("ix_notifications_user_created", "notifications", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_notifications_user_created", table_name="notifications")
    op.drop_column("notifications", "kind")
