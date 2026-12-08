"""US-28 free-plan limits."""

import pytest

from app.domain.plans import LIMITS, Plan, PlanLimitExceeded, check_capacity


def test_free_plan_limits() -> None:
    free = LIMITS[Plan.FREE]
    assert (free.max_locations, free.max_active_items, free.max_users) == (1, 10, 3)


def test_capacity_allows_up_to_limit() -> None:
    check_capacity(10, 9, resource="items")


def test_capacity_blocks_over_limit() -> None:
    with pytest.raises(PlanLimitExceeded) as exc:
        check_capacity(10, 10, resource="items")
    assert exc.value.limit == 10


def test_bulk_import_checked_as_a_whole() -> None:
    with pytest.raises(PlanLimitExceeded):
        check_capacity(10, 5, adding=6, resource="items")


def test_unlimited() -> None:
    check_capacity(None, 10_000, adding=500, resource="items")
