from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPrimaryKey


class ItemTemplate(UUIDPrimaryKey, Timestamps, Base):
    """Global seed data (not tenant-scoped): clinic, restaurant, school (US-10)."""

    __tablename__ = "item_templates"

    industry: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list[TemplateItem]] = relationship(back_populates="template")


class TemplateItem(UUIDPrimaryKey, Base):
    __tablename__ = "template_items"

    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("item_templates.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100))
    default_cycle: Mapped[str] = mapped_column(String(20), default="yearly")
    default_custom_days: Mapped[int | None] = mapped_column(Integer)
    hint: Mapped[str | None] = mapped_column(Text)

    template: Mapped[ItemTemplate] = relationship(back_populates="items")
