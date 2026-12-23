"""US-09: renew an item from the dashboard, see its history and a healthy dashboard (RT-209)."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, open_page, sign_in

pytestmark = pytest.mark.critical


def shown(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def test_renew_from_the_dashboard(page: Page, workspace: Workspace) -> None:
    today = datetime.now(UTC).date()
    old, wrong, right = (today + timedelta(days=n) for n in (3, 800, 400))
    clinic = workspace.location("Main Clinic")
    workspace.item("Lift permit", clinic, workspace.owner, expiry=old.isoformat())
    sign_in(page, workspace.owner)
    open_page(page, "Dashboard")
    expect(page.get_by_role("link", name=re.compile(r"^0\s*Healthy"))).to_be_visible()

    # Two clicks from the dashboard.
    page.get_by_role("main").get_by_role("link", name="Lift permit").first.click()
    page.get_by_role("link", name="Renew", exact=True).click()
    page.get_by_label("New expiry date").fill(wrong.isoformat())
    page.get_by_role("button", name="Next").click()
    page.get_by_role("button", name="Skip").click()
    page.get_by_role("button", name="Confirm renewal").click()
    expect(page.get_by_role("status")).to_contain_text(f"new expiry date is {shown(wrong)}")

    # That date was a mistake: an earlier one needs confirmation.
    page.get_by_role("link", name="Renew", exact=True).click()
    page.get_by_label("New expiry date").fill(right.isoformat())
    page.get_by_role("button", name="Next").click()
    expect(page.get_by_label("New expiry date")).to_be_focused()
    page.get_by_role("checkbox", name=f"{shown(wrong)}, was wrong").check()
    page.get_by_role("button", name="Next").click()
    page.get_by_role("button", name="Skip").click()
    page.get_by_role("button", name="Confirm renewal").click()
    expect(page.get_by_role("status")).to_contain_text(f"new expiry date is {shown(right)}")

    page.get_by_role("tab", name="Renewal history").click()
    cycles = page.get_by_role("list", name="Renewal history").get_by_role("listitem")
    expect(cycles).to_have_count(3)
    expect(cycles.nth(0)).to_contain_text(shown(right))
    expect(cycles.nth(0)).to_contain_text("Current cycle")
    expect(cycles.nth(1)).to_contain_text(shown(wrong))
    expect(cycles.nth(2)).to_contain_text(shown(old))
    expect(cycles.nth(2)).to_contain_text("by Olivia Owner")
    page.get_by_role("tab", name="Activity").click()
    expect(page.get_by_role("list", name="Activity")).to_contain_text(
        f"Expiry date: {shown(old)} → {shown(wrong)}"
    )

    open_page(page, "Dashboard")
    page.get_by_role("link", name=re.compile(r"^1\s*Healthy")).click()
    page.get_by_role("link", name="Lift permit").first.click()
    expect(heading(page, "Lift permit")).to_be_visible()
