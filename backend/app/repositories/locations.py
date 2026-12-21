from __future__ import annotations

from uuid import UUID

from app.models import Location
from app.repositories.base import TenantRepository


class LocationRepository(TenantRepository[Location]):
    model = Location

    def list_scoped(
        self,
        *,
        location_ids: frozenset[UUID] | None = None,
        restrict_to_locations: bool = False,
        location_id: UUID | None = None,
    ) -> list[Location]:
        stmt = self.query()
        if restrict_to_locations:
            stmt = stmt.where(Location.id.in_(location_ids or frozenset()))
        if location_id is not None:
            stmt = stmt.where(Location.id == location_id)
        return list(self.session.scalars(stmt.order_by(Location.name.asc(), Location.id)).all())
