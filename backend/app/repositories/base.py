"""Tenant-scoped data access (ADR-0004, layer 1 of tenant isolation).

Rule: every query against a TenantScoped model goes through a subclass of
TenantRepository. It always adds ``organization_id = ctx.organization_id``.
RLS in PostgreSQL is the second layer; the isolation test suite is the third.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Generic, TypeVar
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class TenantRepository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, session: Session, organization_id: UUID) -> None:
        if not getattr(self.model, "__tenant_scoped__", False):
            raise TypeError(f"{self.model.__name__} is not TenantScoped")
        self.session = session
        self.organization_id = organization_id

    # Every query starts here — never build a select() on a tenant model elsewhere.
    def query(self) -> Select[ModelT]:
        organization_id = self.model.organization_id  # type: ignore[attr-defined]
        return select(self.model).where(organization_id == self.organization_id)

    def get(self, id_: UUID) -> ModelT | None:
        stmt = self.query().where(self.model.id == id_)  # type: ignore[attr-defined]
        return self.session.scalars(stmt).one_or_none()

    def list(
        self, stmt: Select[ModelT], *, page: int, page_size: int
    ) -> tuple[Sequence[ModelT], int]:
        total = self.session.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        rows = self.session.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).all()
        return rows, int(total or 0)

    def add(self, **values: Any) -> ModelT:
        values.pop("organization_id", None)  # never trust a caller-supplied tenant
        obj = self.model(organization_id=self.organization_id, **values)
        self.session.add(obj)
        self.session.flush()
        return obj

    def count(self, *where: Any) -> int:
        organization_id = self.model.organization_id  # type: ignore[attr-defined]
        stmt = (
            select(func.count())
            .select_from(self.model)
            .where(
                organization_id == self.organization_id,
                *where,
            )
        )
        return int(self.session.scalar(stmt) or 0)
