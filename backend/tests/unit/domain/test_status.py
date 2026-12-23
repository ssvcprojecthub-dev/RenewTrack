"""PRD §8.1 status boundaries. Every boundary day is tested."""

from datetime import date, timedelta

import pytest

from app.domain.status import ItemStatus, StatusThresholds, compute_status, expiry_range

TODAY = date(2027, 1, 15)


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (-30, ItemStatus.EXPIRED),
        (-1, ItemStatus.EXPIRED),
        (0, ItemStatus.EXPIRING_7),  # expires today: still valid
        (7, ItemStatus.EXPIRING_7),
        (8, ItemStatus.EXPIRING_30),
        (30, ItemStatus.EXPIRING_30),
        (31, ItemStatus.EXPIRING_90),
        (90, ItemStatus.EXPIRING_90),
        (91, ItemStatus.HEALTHY),
        (1000, ItemStatus.HEALTHY),
    ],
)
def test_status_boundaries(days: int, expected: ItemStatus) -> None:
    assert compute_status(TODAY + timedelta(days=days), TODAY) is expected


def test_archived_wins_over_expiry() -> None:
    assert compute_status(TODAY - timedelta(days=10), TODAY, archived=True) is ItemStatus.ARCHIVED


def test_custom_thresholds() -> None:
    t = StatusThresholds(expiring_7=14, expiring_30=45, expiring_90=120)
    assert compute_status(TODAY + timedelta(days=10), TODAY, thresholds=t) is ItemStatus.EXPIRING_7
    assert (
        compute_status(TODAY + timedelta(days=100), TODAY, thresholds=t) is ItemStatus.EXPIRING_90
    )


def test_invalid_thresholds_rejected() -> None:
    with pytest.raises(ValueError):
        StatusThresholds(expiring_7=30, expiring_30=30, expiring_90=90)


@pytest.mark.parametrize("thresholds", [StatusThresholds(), StatusThresholds(0, 1, 200)])
@pytest.mark.parametrize("status", [s for s in ItemStatus if s is not ItemStatus.ARCHIVED])
def test_expiry_range_holds_exactly_the_dates_with_that_status(
    status: ItemStatus, thresholds: StatusThresholds
) -> None:
    first, last = expiry_range(status, TODAY, thresholds)
    for n in range(-210, 211):
        day = TODAY + timedelta(days=n)
        inside = (first is None or day >= first) and (last is None or day <= last)
        assert inside is (compute_status(day, TODAY, thresholds=thresholds) is status), n


def test_archived_has_no_expiry_range() -> None:
    with pytest.raises(ValueError):
        expiry_range(ItemStatus.ARCHIVED, TODAY)
