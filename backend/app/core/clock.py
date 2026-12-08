"""Injectable clock. Never call date.today()/datetime.now() in services or domain code.

Tests replace the clock (or freeze time with time-machine) to cover boundary
days, DST changes, and leap years deterministically.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now_utc(self) -> datetime: ...


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(UTC)


def local_today(clock: Clock, tz_name: str) -> date:
    """Today's calendar date in the given IANA time zone (PRD §9.6)."""
    return clock.now_utc().astimezone(ZoneInfo(tz_name)).date()


system_clock = SystemClock()
