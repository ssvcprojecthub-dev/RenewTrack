"""Item status calculation (PRD §8.1).

Pure functions only: no I/O, no framework imports. ``today_local`` must be the
current date in the *location's* time zone (see ``app.core.clock``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class ItemStatus(StrEnum):
    EXPIRED = "expired"
    EXPIRING_7 = "expiring_7"
    EXPIRING_30 = "expiring_30"
    EXPIRING_90 = "expiring_90"
    HEALTHY = "healthy"
    ARCHIVED = "archived"


@dataclass(frozen=True, slots=True)
class StatusThresholds:
    """Upper bounds (inclusive, in days) for each 'expiring' bucket. Org-configurable."""

    expiring_7: int = 7
    expiring_30: int = 30
    expiring_90: int = 90

    def __post_init__(self) -> None:
        if not (0 <= self.expiring_7 < self.expiring_30 < self.expiring_90):
            raise ValueError("Thresholds must satisfy 0 <= t7 < t30 < t90")


DEFAULT_THRESHOLDS = StatusThresholds()


def days_until_expiry(expiry_date: date, today_local: date) -> int:
    """Whole days until expiry. 0 = expires today, negative = overdue."""
    return (expiry_date - today_local).days


def compute_status(
    expiry_date: date,
    today_local: date,
    *,
    archived: bool = False,
    thresholds: StatusThresholds = DEFAULT_THRESHOLDS,
) -> ItemStatus:
    """Return the status bucket for an item.

    An item is valid through the end of its expiry date, so ``days == 0`` is
    "expiring", not "expired".
    """
    if archived:
        return ItemStatus.ARCHIVED

    days = days_until_expiry(expiry_date, today_local)
    if days < 0:
        return ItemStatus.EXPIRED
    if days <= thresholds.expiring_7:
        return ItemStatus.EXPIRING_7
    if days <= thresholds.expiring_30:
        return ItemStatus.EXPIRING_30
    if days <= thresholds.expiring_90:
        return ItemStatus.EXPIRING_90
    return ItemStatus.HEALTHY
