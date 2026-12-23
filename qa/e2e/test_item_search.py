"""US-17: find items by search, filters, order and page (RT-266)."""

import csv
import re
from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, sign_in

pytestmark = pytest.mark.critical


def in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def rows(page: Page) -> list[str]:
    """Titles in the list, from top to bottom."""
    links = page.get_by_role("main").locator('a[href^="/items/"]:not([href="/items/new"])')
    return [text.split("\n")[0] for text in links.all_inner_texts()]


def test_find_an_item_and_export_the_list(page: Page, workspace: Workspace) -> None:
    here, owner = workspace.location("Main Clinic"), workspace.owner
    workspace.item("Lift inspection", here, owner, in_days(20))
    workspace.item("Fire permit", here, owner, in_days(200))
    workspace.item("Fire alarm test", here, owner, in_days(3))
    workspace.item("Trade licence", here, owner, in_days(-2))
    sign_in(page, owner)
    page.goto("/items")
    expect(heading(page, "All items (4)")).to_be_visible()
    assert rows(page) == ["Trade licence", "Fire alarm test", "Lift inspection", "Fire permit"]

    search = page.get_by_role("searchbox", name="Search items")
    search.fill("fire")
    search.press("Enter")
    expect(heading(page, "All items (2)")).to_be_visible()
    page.get_by_label("Sort by").select_option("-expiry_date")
    expect(page).to_have_url(re.compile(r"/items\?q=fire&sort=-expiry_date$"))
    page.get_by_label("Location").select_option("Main Clinic")
    expect(page.get_by_text("Location: Main Clinic")).to_be_visible()
    expect(page.get_by_role("status")).to_have_text("Showing 1–2 of 2")
    assert rows(page) == ["Fire permit", "Fire alarm test"]

    with page.expect_download() as download:
        page.get_by_role("button", name="Export").click()
    with open(download.value.path(), encoding="utf-8") as file:
        assert [r["title"] for r in csv.DictReader(file)] == ["Fire permit", "Fire alarm test"]

    page.get_by_label("Status").select_option("Expiring in 7 days")
    expect(heading(page, "Expiring in 7 days (1)")).to_be_visible()
    page.reload()  # the filters are in the address
    expect(heading(page, "Expiring in 7 days (1)")).to_be_visible()
    expect(search).to_have_value("fire")
    page.get_by_role("link", name=re.compile("^Remove filter Status")).click()
    expect(heading(page, "All items (2)")).to_be_visible()
    page.get_by_role("link", name="Clear filters").click()
    expect(heading(page, "All items (4)")).to_be_visible()


def test_a_dashboard_count_opens_exactly_those_items(page: Page, workspace: Workspace) -> None:
    here, owner = workspace.location("Main Clinic"), workspace.owner
    workspace.item("Fire permit", here, owner, in_days(200))
    workspace.item("Fire alarm test", here, owner, in_days(3))
    workspace.item("Trade licence", here, owner, in_days(-2))
    sign_in(page, owner)
    page.goto("/dashboard")
    page.get_by_role("link", name=re.compile(r"^\d+\s*Expired")).click()
    expect(heading(page, "Expired (1)")).to_be_visible()
    assert rows(page) == ["Trade licence"]


def test_a_long_list_has_pages(page: Page, workspace: Workspace, upgrade) -> None:
    upgrade(workspace)  # the free plan allows 10 items
    here = workspace.location("Main Clinic")
    for n in range(1, 28):
        workspace.item(f"Permit {n:02}", here, workspace.owner, in_days(100 + n))
    sign_in(page, workspace.owner)
    page.goto("/items")
    status = page.get_by_role("status")
    expect(status).to_have_text("Showing 1–25 of 27")
    page.get_by_role("link", name="Next").click()
    expect(status).to_have_text("Showing 26–27 of 27")
    assert rows(page) == ["Permit 26", "Permit 27"]
    page.go_back()
    expect(status).to_have_text("Showing 1–25 of 27")
