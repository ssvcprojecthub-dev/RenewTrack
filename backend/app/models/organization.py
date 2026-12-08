from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TenantScoped, Timestamps, UUIDPrimaryKey


class Organization(UUIDPrimaryKey, Timestamps, Base):
    """The tenant boundary."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200))
    plan: Mapped[str] = mapped_column(String(20), default="free")
    default_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    status_thresholds: Mapped[dict[str, int]] = mapped_column(
        JSONB, default=lambda: {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}
    )

    memberships: Mapped[list[Membership]] = relationship(back_populates="organization")


class Membership(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    """A user's role within one organization (users may belong to many — consultant stretch)."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="active")

    organization: Mapped[Organization] = relationship(back_populates="memberships")


class Invitation(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    __tablename__ = "invitations"

    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
