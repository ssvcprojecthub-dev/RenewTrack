"""US-23: saying that an overdue renewal is being worked on."""

from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, sign_in

pytestmark = pytest.mark.critical


def test_acknowledge_an_overdue_item(page: Page, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    sam = workspace.member("Sam Staff", "staff", clinic)
    expired = (datetime.now(UTC).date() - timedelta(days=2)).isoformat()
    workspace.item("Fire permit", clinic, sam, expired)
    sign_in(page, sam)
    page.get_by_role("link", name="Fire permit").first.click()
    expect(heading(page, "Fire permit")).to_be_visible()
    page.get_by_role("button", name="I'm working on it").click()
    said = page.get_by_text("Sam Staff said on")
    expect(said).to_be_visible()

    page.context.clear_cookies()
    sign_in(page, workspace.owner)
    page.get_by_role("link", name="Fire permit").first.click()
    expect(said).to_be_visible()
    page.get_by_role("tab", name="Activity").click()
    expect(page.get_by_role("list", name="Activity")).to_contain_text(
        "Sam Staff is working on the overdue renewal"
    )
