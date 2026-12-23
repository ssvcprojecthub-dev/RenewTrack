"""US-16: the dashboard counts items by status, for all locations and for each (RT-258)."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, sign_in

pytestmark = pytest.mark.critical


def in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def expect_counts(page: Page, counts: dict[str, int]) -> None:
    for label, count in counts.items():
        card = page.get_by_role("link", name=re.compile(rf"^\d+\s*{label}\s*View list$"))
        expect(card).to_have_text(re.compile(rf"^{count}{label}"))


def test_counts_per_status_and_location(page: Page, workspace: Workspace, upgrade) -> None:
    upgrade(workspace)  # the free plan allows one location
    north, south = workspace.location("North"), workspace.location("South")
    owner = workspace.owner
    maya = workspace.member("Maya Manager", "manager", south)
    # Away from the limits, so the date changing during the test makes no difference.
    for title, place, days in [
        ("Trade licence", north, -10),
        ("Lift inspection", north, 20),
        ("Fire alarm test", north, 4),
        ("Fire permit", north, 200),
        ("Food licence", south, -3),
        ("Insurance", south, 60),
    ]:
        workspace.item(title, place, owner, in_days(days))

    sign_in(page, owner)
    page.goto("/dashboard")
    everything = {
        "Expired": 2,
        "Expiring in 7 days": 1,
        "Expiring in 30 days": 1,
        "Expiring in 90 days": 1,
        "Healthy": 1,
        "Archived": 0,
    }
    expect_counts(page, everything)
    places = page.get_by_role("region", name="By location")
    # Expired, in 30 days, active
    expect(places.get_by_role("row", name=re.compile("^North"))).to_have_text("North124")
    expect(places.get_by_role("row", name=re.compile("^South"))).to_have_text("South102")
    places.get_by_role("link", name="South").click()
    expect(heading(page, "All items (2)")).to_be_visible()

    # A manager counts only their own location.
    page.context.clear_cookies()
    sign_in(page, maya)
    page.goto("/dashboard")
    expect_counts(page, {"Expired": 1, "Expiring in 90 days": 1, "Healthy": 0})
    page.get_by_role("link", name=re.compile(r"^\d+\s*Expired")).click()
    expect(heading(page, "Expired (1)")).to_be_visible()
    expect(page.get_by_role("link", name="Food licence")).to_be_visible()
