from __future__ import annotations

from app.models import Location
from app.repositories.base import TenantRepository


class LocationRepository(TenantRepository[Location]):
    model = Location
