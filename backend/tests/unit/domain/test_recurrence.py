"""US-08: next expiry incl. month-end and leap years."""

from datetime import date, timedelta

import pytest

from app.domain.recurrence import CycleType, add_months, next_expiry


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2027, 1, 15), 1, date(2027, 2, 15)),
        (date(2027, 1, 31), 1, date(2027, 2, 28)),  # clamp
        (date(2027, 2, 28), 1, date(2027, 3, 31)),  # month-end sticks
        (date(2027, 4, 30), 1, date(2027, 5, 31)),  # month-end sticks
        (date(2027, 3, 30), 1, date(2027, 4, 30)),  # 30th of a 31-day month: not month-end
        (date(2028, 1, 31), 1, date(2028, 2, 29)),  # leap year
        (date(2028, 2, 29), 12, date(2029, 2, 28)),  # leap day + 1 year
        (date(2027, 11, 30), 3, date(2028, 2, 29)),  # quarter across year + leap
        (date(2027, 12, 15), 1, date(2028, 1, 15)),  # year rollover
    ],
)
def test_add_months(start: date, months: int, expected: date) -> None:
    assert add_months(start, months) == expected


def test_cycle_types() -> None:
    e = date(2027, 3, 31)
    assert next_expiry(e, CycleType.MONTHLY) == date(2027, 4, 30)
    assert next_expiry(e, CycleType.QUARTERLY) == date(2027, 6, 30)
    assert next_expiry(e, CycleType.YEARLY) == date(2028, 3, 31)
    assert next_expiry(e, CycleType.CUSTOM, 45) == date(2027, 5, 15)
    assert next_expiry(e, CycleType.NONE) is None


@pytest.mark.parametrize("bad", [None, 0, -5])
def test_custom_requires_positive_days(bad: int | None) -> None:
    with pytest.raises(ValueError):
        next_expiry(date(2027, 1, 1), CycleType.CUSTOM, bad)


# RT-199. The same list is in frontend/src/lib/recurrence.test.ts: change both.
@pytest.mark.parametrize(
    ("previous", "cycle", "days", "expected"),
    [
        ("2027-01-31", "monthly", None, "2027-02-28"),
        ("2028-01-31", "monthly", None, "2028-02-29"),
        ("2027-01-30", "monthly", None, "2027-02-28"),
        ("2028-01-30", "monthly", None, "2028-02-29"),
        ("2027-02-28", "monthly", None, "2027-03-31"),
        ("2028-02-28", "monthly", None, "2028-03-28"),
        ("2028-02-29", "monthly", None, "2028-03-31"),
        ("2027-03-30", "monthly", None, "2027-04-30"),
        ("2027-12-31", "monthly", None, "2028-01-31"),
        ("2026-11-30", "quarterly", None, "2027-02-28"),
        ("2027-11-30", "quarterly", None, "2028-02-29"),
        ("2027-11-29", "quarterly", None, "2028-02-29"),
        ("2027-08-31", "quarterly", None, "2027-11-30"),
        ("2028-02-29", "yearly", None, "2029-02-28"),
        ("2027-02-28", "yearly", None, "2028-02-29"),
        ("2028-02-28", "yearly", None, "2029-02-28"),
        ("2099-02-28", "yearly", None, "2100-02-28"),
        ("2028-02-28", "custom", 1, "2028-02-29"),
        ("2027-02-28", "custom", 1, "2027-03-01"),
        ("2027-03-27", "custom", 1, "2027-03-28"),
        ("2027-10-30", "custom", 2, "2027-11-01"),
        ("2027-03-31", "custom", 365, "2028-03-30"),
        ("2027-01-01", "custom", 3650, "2036-12-29"),
        ("9999-12-01", "monthly", None, None),
        ("9999-12-31", "custom", 1, None),
        ("2027-03-31", "none", None, None),
    ],
)
def test_date_edge_cases(previous: str, cycle: str, days: int | None, expected: str | None) -> None:
    result = next_expiry(date.fromisoformat(previous), CycleType(cycle), days)
    assert (result.isoformat() if result else None) == expected


@pytest.mark.parametrize("months", [1, 3, 12])
def test_every_day_of_a_leap_cycle(months: int) -> None:
    """Four years of dates: always later, in the right month, and month-ends stay month-ends."""
    d = date(2027, 1, 1)
    while d < date(2031, 1, 1):
        result = add_months(d, months)
        assert (result.year * 12 + result.month) - (d.year * 12 + d.month) == months
        was_last, is_last = ((x + timedelta(1)).day == 1 for x in (d, result))
        assert is_last if was_last else (result.day == d.day or (is_last and result.day < d.day))
        d += timedelta(1)


def test_a_year_of_monthly_renewals_does_not_drift() -> None:
    d = date(2027, 1, 31)
    for _ in range(12):
        d = add_months(d, 1)
    assert d == date(2028, 1, 31)
