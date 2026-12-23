from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import Select, or_

from app.models import ComplianceItem, ItemCycle
from app.repositories.base import TenantRepository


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
        q: str | None = None,
        include_archived: bool = False,
        only_archived: bool = False,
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
        if q:
            like = f"%{q}%"
            stmt = stmt.where(or_(m.title.ilike(like), m.reference_number.ilike(like)))
        return stmt.order_by(m.current_expiry_date.asc(), m.id)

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
