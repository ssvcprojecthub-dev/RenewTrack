"""Injectable clock. Never call date.today()/datetime.now() in services or domain code.

Tests replace the clock (or freeze time with time-machine) to cover boundary
days, DST changes, and leap years deterministically.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Legacy IANA aliases that browsers (e.g. Chrome on Windows) still emit but minimal
# Linux tzdata (python:3.11-slim) omits.
_TIMEZONE_ALIASES: dict[str, str] = {
    "Asia/Calcutta": "Asia/Kolkata",
    "Asia/Katmandu": "Asia/Kathmandu",
    "Asia/Saigon": "Asia/Ho_Chi_Minh",
    "Asia/Rangoon": "Asia/Yangon",
    "Europe/Kiev": "Europe/Kyiv",
    "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
    "America/Indianapolis": "America/Indiana/Indianapolis",
    "Africa/Asmera": "Africa/Asmara",
    "America/Catamarca": "America/Argentina/Catamarca",
    "America/Cordoba": "America/Argentina/Cordoba",
    "America/Godthab": "America/Nuuk",
    "America/Jujuy": "America/Argentina/Jujuy",
    "America/Louisville": "America/Kentucky/Louisville",
    "America/Mendoza": "America/Argentina/Mendoza",
    "Atlantic/Faeroe": "Atlantic/Faroe",
    "Pacific/Enderbury": "Pacific/Kanton",
    "Pacific/Ponape": "Pacific/Pohnpei",
    "Pacific/Truk": "Pacific/Chuuk",
    "US/Eastern": "America/New_York",
    "US/Central": "America/Chicago",
    "US/Mountain": "America/Denver",
    "US/Pacific": "America/Los_Angeles",
}


def normalize_timezone(tz_name: str) -> str:
    """Resolve legacy browser IANA aliases and validate via ZoneInfo."""
    canonical = _TIMEZONE_ALIASES.get(tz_name.strip(), tz_name.strip())
    try:
        ZoneInfo(canonical)
    except ValueError as exc:  # not even a possible name: empty, or a path
        raise ZoneInfoNotFoundError(canonical) from exc
    return canonical


class Clock(Protocol):
    def now_utc(self) -> datetime: ...


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(UTC)


def local_today(clock: Clock, tz_name: str) -> date:
    """Today's calendar date in the given IANA time zone (PRD §9.6)."""
    return clock.now_utc().astimezone(ZoneInfo(tz_name)).date()


system_clock = SystemClock()
