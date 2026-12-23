"""US-20: the organization's reminder schedule, and an item with its own (RT-283)."""

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, open_page, sign_in

pytestmark = pytest.mark.critical


def test_reminder_schedules(page: Page, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    workspace.item("Lift permit", clinic, workspace.owner)
    sign_in(page, workspace.owner)

    open_page(page, "Settings")
    days = page.get_by_label("Days before expiry")
    expect(days).to_have_value("90, 60, 30, 14, 7, 1")
    days.fill("45, soon")
    page.get_by_role("button", name="Save reminder defaults").click()
    expect(days).to_be_focused()
    expect(page.get_by_text("separated by commas.")).to_be_visible()
    days.fill("10, 45")
    page.get_by_role("button", name="Save reminder defaults").click()
    expect(page.get_by_role("status")).to_contain_text("Reminder schedule saved.")
    page.reload()
    expect(days).to_have_value("45, 10")

    open_page(page, "Items")
    page.get_by_role("link", name="Lift permit").first.click()
    page.get_by_role("tab", name="Reminders").click()
    panel = page.get_by_role("tabpanel", name="Reminders")
    expect(panel).to_contain_text("follows the organization's reminder schedule")
    expect(panel).to_contain_text("45, 10 days before")
    panel.get_by_role("button", name="Change for this item").click()
    panel.get_by_label("Days before expiry").fill("20")
    panel.get_by_role("button", name="Save schedule").click()
    expect(panel).to_contain_text("has its own reminder schedule")
    page.get_by_role("tab", name="Activity").click()
    expect(page.get_by_role("list", name="Activity")).to_contain_text(
        "Days before expiry: 45, 10 → 20"
    )
    page.get_by_role("tab", name="Reminders").click()
    panel.get_by_role("button", name="Use the organization's schedule").click()
    expect(panel).to_contain_text("follows the organization's reminder schedule")

    open_page(page, "Notifications")
    early = page.get_by_role("checkbox", name="more than 30 days")
    expect(early).to_be_checked()
    early.click()
    expect(early).not_to_be_checked()
    expect(early).to_be_enabled()
    page.reload()
    expect(early).not_to_be_checked()
