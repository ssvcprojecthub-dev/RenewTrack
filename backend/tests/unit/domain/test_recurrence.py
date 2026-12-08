"""US-08: next expiry incl. month-end and leap years."""

from datetime import date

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
