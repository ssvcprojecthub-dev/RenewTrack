from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TenantScoped, Timestamps, UUIDPrimaryKey


class ImportJob(UUIDPrimaryKey, TenantScoped, Timestamps, Base):
    """CSV import (US-11). Processed asynchronously by a worker."""

    __tablename__ = "import_jobs"

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    file_key: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_failed: Mapped[int] = mapped_column(Integer, default=0)
    # [{"line": 7, "errors": ["expiry_date: required"]}, ...]
    report: Mapped[list[dict[str, object]]] = mapped_column(JSONB, default=list)
