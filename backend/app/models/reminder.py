from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TenantScoped, Timestamps, UUIDPrimaryKey


class ReminderRule(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    """item_id NULL = organization default; otherwise a per-item override (US-20)."""

    __tablename__ = "reminder_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "item_id"),
        # The constraint above lets any number of NULLs through.
        Index(
            "uq_reminder_rules_default",
            "organization_id",
            unique=True,
            postgresql_where="item_id IS NULL",
        ),
    )

    item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("compliance_items.id", ondelete="CASCADE")
    )
    offsets_days: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), default=lambda: [90, 60, 30, 14, 7, 1]
    )
    overdue_repeat_days: Mapped[int] = mapped_column(Integer, default=3)
    escalate_owner_after_days: Mapped[int] = mapped_column(Integer, default=7)


class ReminderLog(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    """Idempotent outbox for reminders and escalations (ADR-0005)."""

    __tablename__ = "reminder_logs"
    __table_args__ = (
        # THE idempotency key: a retry/restart can never create a second row.
        UniqueConstraint(
            "cycle_id",
            "kind",
            "offset_days",
            "channel",
            "recipient_user_id",
            name="uq_reminder_logs_idempotency",
        ),
        Index(
            "ix_reminder_logs_pending",
            "status",
            "scheduled_for",
            postgresql_where="status = 'pending'",
        ),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("compliance_items.id", ondelete="CASCADE")
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("item_cycles.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(30))  # reminder|escalation_manager|escalation_owner
    offset_days: Mapped[int] = mapped_column(Integer)  # negative = overdue
    channel: Mapped[str] = mapped_column(String(20))  # email|in_app
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # pending|sending|sent|failed|bounced|cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
