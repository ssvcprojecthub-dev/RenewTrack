"""Per-request context passed from the API layer into services."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.permissions import Actor


@dataclass(frozen=True, slots=True)
class RequestContext:
    session: Session  # already bound to the tenant via SET LOCAL app.current_org
    organization_id: UUID
    membership_id: UUID
    actor: Actor
    ip: str | None = None
