"""Time zone names accepted for locations and organizations (US-04, RT-166)."""

from __future__ import annotations

from zoneinfo import ZoneInfoNotFoundError

import pytest

from app.core.clock import _TIMEZONE_ALIASES, normalize_timezone


@pytest.mark.parametrize(
    ("name", "stored"),
    [
        ("Asia/Kolkata", "Asia/Kolkata"),
        ("  Europe/London ", "Europe/London"),
        ("Asia/Calcutta", "Asia/Kolkata"),  # still sent by some browsers
        ("America/Godthab", "America/Nuuk"),
        ("UTC", "UTC"),
    ],
)
def test_known_zones_are_stored_under_their_current_name(name, stored):
    assert normalize_timezone(name) == stored


@pytest.mark.parametrize("name", ["", "Mars/Base", "Asia", "../etc/passwd", "/etc/passwd", "a\0b"])
def test_anything_else_is_reported_as_unknown(name):
    with pytest.raises(ZoneInfoNotFoundError):
        normalize_timezone(name)


def test_every_old_name_leads_to_a_real_zone():
    for old, new in _TIMEZONE_ALIASES.items():
        assert normalize_timezone(old) == new
