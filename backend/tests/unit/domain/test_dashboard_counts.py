"""Unit tests for dashboard status aggregation and configurable thresholds (RT-256, RT-253)."""

from datetime import date, timedelta

import pytest

from app.domain.status import (
    DEFAULT_THRESHOLDS,
    StatusCounts,
    StatusThresholds,
    count_item_statuses,
    parse_status_thresholds,
)

TODAY = date(2027, 2, 10)


def test_parse_status_thresholds_defaults_and_partial() -> None:
    assert parse_status_thresholds(None) == DEFAULT_THRESHOLDS
    assert parse_status_thresholds({}) == DEFAULT_THRESHOLDS
    assert parse_status_thresholds({"expiring_7": 10}) == StatusThresholds(10, 30, 90)


def test_parse_status_thresholds_rejects_invalid_order() -> None:
    with pytest.raises(ValueError):
        parse_status_thresholds({"expiring_7": 30, "expiring_30": 30, "expiring_90": 90})
    with pytest.raises(ValueError):
        parse_status_thresholds({"expiring_7": -1, "expiring_30": 30, "expiring_90": 90})


def test_count_item_statuses_tallies_all_buckets() -> None:
    entries = [
        (TODAY - timedelta(days=5), TODAY, False),  # expired
        (TODAY, TODAY, False),  # expiring_7
        (TODAY + timedelta(days=7), TODAY, False),  # expiring_7
        (TODAY + timedelta(days=15), TODAY, False),  # expiring_30
        (TODAY + timedelta(days=60), TODAY, False),  # expiring_90
        (TODAY + timedelta(days=120), TODAY, False),  # healthy
        (TODAY - timedelta(days=30), TODAY, True),  # archived
    ]
    counts = count_item_statuses(entries)
    assert counts == StatusCounts(
        expired=1,
        expiring_7=2,
        expiring_30=1,
        expiring_90=1,
        healthy=1,
        archived=1,
    )
    assert counts.total_active == 6


def test_count_item_statuses_with_custom_thresholds() -> None:
    custom = StatusThresholds(expiring_7=14, expiring_30=45, expiring_90=120)
    entries = [
        (TODAY + timedelta(days=10), TODAY, False),  # expiring_7 under custom 14
        (TODAY + timedelta(days=40), TODAY, False),  # expiring_30 under custom 45
        (TODAY + timedelta(days=100), TODAY, False),  # expiring_90 under custom 120
        (TODAY + timedelta(days=150), TODAY, False),  # healthy
    ]
    counts = count_item_statuses(entries, thresholds=custom)
    assert counts == StatusCounts(expiring_7=1, expiring_30=1, expiring_90=1, healthy=1)


def test_status_counts_addition() -> None:
    a = StatusCounts(expired=1, expiring_7=2, healthy=3)
    b = StatusCounts(expired=2, expiring_30=1, archived=4)
    combined = a + b
    assert combined == StatusCounts(expired=3, expiring_7=2, expiring_30=1, healthy=3, archived=4)
    assert combined.total_active == 9
