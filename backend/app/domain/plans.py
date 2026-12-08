"""Plan limits (PRD US-28, §16). Enforced, not billed, in the MVP."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Plan(StrEnum):
    FREE = "free"
    STARTER = "starter"
    PRO = "pro"
    PARTNER = "partner"


@dataclass(frozen=True, slots=True)
class PlanLimits:
    max_locations: int | None
    max_active_items: int | None
    max_users: int | None


LIMITS: dict[Plan, PlanLimits] = {
    Plan.FREE: PlanLimits(max_locations=1, max_active_items=10, max_users=3),
    Plan.STARTER: PlanLimits(None, None, None),
    Plan.PRO: PlanLimits(None, None, None),
    Plan.PARTNER: PlanLimits(None, None, None),
}


class PlanLimitExceeded(Exception):
    def __init__(self, resource: str, limit: int, current: int) -> None:
        self.resource, self.limit, self.current = resource, limit, current
        super().__init__(f"{resource} limit {limit} reached (current {current})")


def check_capacity(limit: int | None, current: int, adding: int = 1, *, resource: str) -> None:
    """Raise if adding ``adding`` units would exceed ``limit``. ``None`` = unlimited."""
    if limit is not None and current + adding > limit:
        raise PlanLimitExceeded(resource, limit, current)
