"""Item status calculation (PRD §8.1).

Pure functions only: no I/O, no framework imports. ``today_local`` must be the
current date in the *location's* time zone (see ``app.core.clock``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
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


def expiry_range(
    status: ItemStatus, today_local: date, thresholds: StatusThresholds = DEFAULT_THRESHOLDS
) -> tuple[date | None, date | None]:
    """First and last expiry date (inclusive) with this status: ``compute_status`` in reverse."""

    def day(n: int) -> date:
        return today_local + timedelta(days=n)

    t = thresholds
    match status:
        case ItemStatus.EXPIRED:
            return None, day(-1)
        case ItemStatus.EXPIRING_7:
            return day(0), day(t.expiring_7)
        case ItemStatus.EXPIRING_30:
            return day(t.expiring_7 + 1), day(t.expiring_30)
        case ItemStatus.EXPIRING_90:
            return day(t.expiring_30 + 1), day(t.expiring_90)
        case ItemStatus.HEALTHY:
            return day(t.expiring_90 + 1), None
        case ItemStatus.ARCHIVED:
            raise ValueError("Archived does not depend on the expiry date")


@dataclass(frozen=True, slots=True)
class StatusCounts:
    """Aggregated counts across all compliance status buckets."""

    expired: int = 0
    expiring_7: int = 0
    expiring_30: int = 0
    expiring_90: int = 0
    healthy: int = 0
    archived: int = 0

    @property
    def total_active(self) -> int:
        return self.expired + self.expiring_7 + self.expiring_30 + self.expiring_90 + self.healthy

    def __add__(self, other: StatusCounts) -> StatusCounts:
        return StatusCounts(
            expired=self.expired + other.expired,
            expiring_7=self.expiring_7 + other.expiring_7,
            expiring_30=self.expiring_30 + other.expiring_30,
            expiring_90=self.expiring_90 + other.expiring_90,
            healthy=self.healthy + other.healthy,
            archived=self.archived + other.archived,
        )


def parse_status_thresholds(raw: Mapping[str, int] | None) -> StatusThresholds:
    """Build validated StatusThresholds from an organization's stored JSON mapping."""
    if not raw:
        return DEFAULT_THRESHOLDS
    return StatusThresholds(
        expiring_7=int(raw.get("expiring_7", DEFAULT_THRESHOLDS.expiring_7)),
        expiring_30=int(raw.get("expiring_30", DEFAULT_THRESHOLDS.expiring_30)),
        expiring_90=int(raw.get("expiring_90", DEFAULT_THRESHOLDS.expiring_90)),
    )


def count_item_statuses(
    items: Iterable[tuple[date, date, bool]],
    *,
    thresholds: StatusThresholds = DEFAULT_THRESHOLDS,
) -> StatusCounts:
    """Tally (expiry_date, today_local, archived) entries into StatusCounts."""
    buckets: dict[ItemStatus, int] = dict.fromkeys(ItemStatus, 0)
    for expiry_date, today_local, archived in items:
        bucket = compute_status(expiry_date, today_local, archived=archived, thresholds=thresholds)
        buckets[bucket] += 1
    return StatusCounts(
        expired=buckets[ItemStatus.EXPIRED],
        expiring_7=buckets[ItemStatus.EXPIRING_7],
        expiring_30=buckets[ItemStatus.EXPIRING_30],
        expiring_90=buckets[ItemStatus.EXPIRING_90],
        healthy=buckets[ItemStatus.HEALTHY],
        archived=buckets[ItemStatus.ARCHIVED],
    )
