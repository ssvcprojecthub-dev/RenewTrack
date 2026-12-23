from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, false, func, or_, true

from app.models import ComplianceItem, ItemCycle
from app.repositories.base import TenantRepository


@dataclass(frozen=True, slots=True)
class ExpiryWindow:
    """Expiry dates to look for, at some locations or (None) at all of them."""

    first: date | None
    last: date | None
    location_ids: frozenset[UUID] | None = None

    def matches(self) -> ColumnElement[bool]:
        m = ComplianceItem
        parts: list[ColumnElement[bool]] = [true()]
        if self.first:
            parts.append(m.current_expiry_date >= self.first)
        if self.last:
            parts.append(m.current_expiry_date <= self.last)
        if self.location_ids is not None:
            parts.append(m.location_id.in_(self.location_ids))
        return and_(*parts)


def _contains_words(q: str) -> Iterable[ColumnElement[bool]]:
    """Every word must appear in one of the searched fields, in any order."""
    m = ComplianceItem
    for word in q.replace("\x00", " ").split():
        yield or_(
            *(
                field.icontains(word, autoescape=True)  # % and _ are ordinary characters
                for field in (m.title, m.reference_number, m.issuing_authority)
            )
        )


class ItemRepository(TenantRepository[ComplianceItem]):
    model = ComplianceItem

    def filtered(
        self,
        *,
        location_ids: frozenset[UUID] | None = None,
        restrict_to_locations: bool = False,
        location_id: UUID | None = None,
        category_id: UUID | None = None,
        responsible_user_id: UUID | None = None,
        expiry_from: date | None = None,
        expiry_to: date | None = None,
        expiry_windows: Sequence[ExpiryWindow] | None = None,
        q: str | None = None,
        include_archived: bool = False,
        only_archived: bool = False,
        sort: str = "expiry_date",
    ) -> Select[ComplianceItem]:
        m = ComplianceItem
        stmt = self.query()
        if restrict_to_locations:
            stmt = stmt.where(m.location_id.in_(location_ids or frozenset()))
        if only_archived:
            stmt = stmt.where(m.archived_at.is_not(None))
        elif not include_archived:
            stmt = stmt.where(m.archived_at.is_(None))
        if location_id:
            stmt = stmt.where(m.location_id == location_id)
        if category_id:
            stmt = stmt.where(m.category_id == category_id)
        if responsible_user_id:
            stmt = stmt.where(m.responsible_user_id == responsible_user_id)
        if expiry_from:
            stmt = stmt.where(m.current_expiry_date >= expiry_from)
        if expiry_to:
            stmt = stmt.where(m.current_expiry_date <= expiry_to)
        if expiry_windows is not None:
            stmt = stmt.where(or_(false(), *(w.matches() for w in expiry_windows)))
        if q:
            stmt = stmt.where(*_contains_words(q))
        column: Any = m.current_expiry_date
        if sort.endswith("title"):
            column = func.lower(m.title)
        elif include_archived and not only_archived:
            stmt = stmt.order_by(m.archived_at.is_not(None))  # nothing is urgent about these
        # The ID makes the order complete, so no item is skipped or repeated between pages.
        return stmt.order_by(column.desc() if sort.startswith("-") else column.asc(), m.id)

    def active_count(self) -> int:
        return self.count(ComplianceItem.archived_at.is_(None))

    def list_for_summary(
        self,
        *,
        location_ids: frozenset[UUID] | None = None,
        restrict_to_locations: bool = False,
        location_id: UUID | None = None,
        responsible_user_id: UUID | None = None,
    ) -> list[ComplianceItem]:
        stmt = self.query()
        if restrict_to_locations:
            stmt = stmt.where(ComplianceItem.location_id.in_(location_ids or frozenset()))
        if location_id is not None:
            stmt = stmt.where(ComplianceItem.location_id == location_id)
        if responsible_user_id is not None:
            stmt = stmt.where(ComplianceItem.responsible_user_id == responsible_user_id)
        return list(self.session.scalars(stmt).all())


class CycleRepository(TenantRepository[ItemCycle]):
    model = ItemCycle
