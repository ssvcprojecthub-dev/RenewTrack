"""US-27: organization settings page, persistence, access control, and audit log (RT-329)."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, menu, open_page, row, sign_in

pytestmark = pytest.mark.critical


def test_owner_updates_organization_settings_and_audit_records_it(
    page: Page, workspace: Workspace
) -> None:
    sign_in(page, workspace.owner)
    open_page(page, "Settings")
    expect(heading(page, "Settings")).to_be_visible()

    name_input = page.get_by_label("Organization name")
    tz_select = page.get_by_label("Default time zone")
    urgent_input = page.get_by_label("Urgent window (days)")
    soon_input = page.get_by_label("Soon window (days)")
    early_input = page.get_by_label("Early window (days)")

    expect(name_input).to_have_value(workspace.name)
    expect(tz_select).to_have_value("UTC")
    expect(urgent_input).to_have_value("7")
    expect(soon_input).to_have_value("30")
    expect(early_input).to_have_value("90")

    # Client-side validation catches invalid values without calling the API.
    name_input.fill("A")
    soon_input.fill("5")
    page.get_by_role("button", name="Save organization").click()
    expect(name_input).to_be_focused()
    expect(page.get_by_text("Enter an organization name (2 to 200 characters).")).to_be_visible()
    expect(page.get_by_text("Must be greater than the urgent window.")).to_be_visible()

    name_input.fill("Harbour Medical Clinic")
    tz_select.select_option("Asia/Kolkata")
    urgent_input.fill("10")
    soon_input.fill("45")
    early_input.fill("120")
    page.get_by_role("button", name="Save organization").click()

    expect(page.get_by_role("status")).to_contain_text("Organization settings saved.")
    page.reload()
    expect(name_input).to_have_value("Harbour Medical Clinic")
    expect(tz_select).to_have_value("Asia/Kolkata")
    expect(urgent_input).to_have_value("10")
    expect(soon_input).to_have_value("45")
    expect(early_input).to_have_value("120")

    open_page(page, "Audit log")
    entry = row(page, "Olivia Owner changed the organization settings")
    expect(entry).to_be_visible()
    expect(entry).to_contain_text(f"Name: {workspace.name} → Harbour Medical Clinic")
    expect(entry).to_contain_text("Time zone: UTC → Asia/Kolkata")
    expect(entry).to_contain_text("Expiring within (days): 7, 30, 90 → 10, 45, 120")


def test_non_owner_cannot_open_organization_settings(page: Page, workspace: Workspace) -> None:
    here = workspace.location("Main Clinic")
    admin = workspace.member("Alex Admin", "admin", here)
    sign_in(page, admin)

    expect(menu(page).get_by_role("link", name="Settings")).to_have_count(0)
    page.goto("/settings")
    expect(heading(page, "Settings")).to_have_count(0)
    expect(page.get_by_role("main").get_by_role("heading").first).to_be_visible()
