from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TenantScoped, Timestamps, UUIDPrimaryKey


class Category(UUIDPrimaryKey, Timestamps, Base):
    """System categories have organization_id NULL; custom ones belong to an org (US-12)."""

    __tablename__ = "categories"

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))


class ComplianceItem(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    __tablename__ = "compliance_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "location_id"],
            ["locations.organization_id", "locations.id"],
            name="fk_items_location_same_org",
        ),
        # coalesce: a check that comes out as NULL would let the row through.
        CheckConstraint(
            "cycle_type <> 'custom' OR coalesce(cycle_custom_days, 0) > 0", name="custom_days"
        ),
        Index(
            "ix_items_org_expiry_active",
            "organization_id",
            "current_expiry_date",
            postgresql_where="archived_at IS NULL",
        ),
        Index("ix_items_org_location", "organization_id", "location_id"),
        Index("ix_items_org_owner", "organization_id", "responsible_user_id"),
        Index("ix_items_tags", "tags", postgresql_using="gin"),
    )

    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("categories.id"))
    responsible_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    title: Mapped[str] = mapped_column(String(200))
    issuing_authority: Mapped[str | None] = mapped_column(String(200))
    reference_number: Mapped[str | None] = mapped_column(String(100))
    cycle_type: Mapped[str] = mapped_column(String(20), default="none")
    cycle_custom_days: Mapped[int | None] = mapped_column(Integer)
    current_cycle_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("item_cycles.id", use_alter=True)
    )
    # Denormalised from the current cycle for fast list/filter/sort.
    current_expiry_date: Mapped[date] = mapped_column(Date)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    cycles: Mapped[list[ItemCycle]] = relationship(
        back_populates="item",
        foreign_keys="ItemCycle.item_id",
        order_by="ItemCycle.expiry_date.desc()",
    )


class ItemCycle(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    """One validity period. Renewing closes the current cycle and opens a new one (US-09)."""

    __tablename__ = "item_cycles"
    __table_args__ = (
        CheckConstraint(
            "issue_date IS NULL OR issue_date < expiry_date", name="issue_before_expiry"
        ),
        Index("uq_item_cycles_one_current", "item_id", unique=True, postgresql_where="is_current"),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("compliance_items.id", ondelete="CASCADE"), index=True
    )
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    renewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    renewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    # Someone said they are working on the overdue renewal (US-23).
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )

    item: Mapped[ComplianceItem] = relationship(back_populates="cycles", foreign_keys=[item_id])
