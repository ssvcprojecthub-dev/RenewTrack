"""Renewal cycle calculation (PRD US-08, §9.6).

Month arithmetic uses the "sticky end-of-month" rule:
  * the day is clamped to the target month's length (Jan 31 + 1m -> Feb 28);
  * if the source date is the last day of its month, the result is the last
    day of the target month (Feb 28 + 1m -> Mar 31).
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from enum import StrEnum


class CycleType(StrEnum):
    NONE = "none"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"
    CUSTOM = "custom"


_MONTHS: dict[CycleType, int] = {
    CycleType.MONTHLY: 1,
    CycleType.QUARTERLY: 3,
    CycleType.YEARLY: 12,
}


def _last_day(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def add_months(d: date, months: int) -> date:
    """Add ``months`` to ``d`` using the sticky end-of-month rule."""
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last = _last_day(year, month)
    if d.day == _last_day(d.year, d.month):
        return date(year, month, last)
    return date(year, month, min(d.day, last))


def next_expiry(
    previous_expiry: date,
    cycle_type: CycleType,
    custom_days: int | None = None,
) -> date | None:
    """Suggest the next expiry date.

    Returns ``None`` for ``CycleType.NONE``, and past the last date there is (year 9999).
    The result is a suggestion: the user confirms the date printed on the
    renewed certificate (US-09).
    """
    if cycle_type is CycleType.NONE:
        return None
    if cycle_type is CycleType.CUSTOM and (not custom_days or custom_days <= 0):
        raise ValueError("custom cycle requires custom_days > 0")
    try:
        if cycle_type is CycleType.CUSTOM:
            return previous_expiry + timedelta(days=custom_days or 0)
        return add_months(previous_expiry, _MONTHS[cycle_type])
    except (ValueError, OverflowError):
        return None
