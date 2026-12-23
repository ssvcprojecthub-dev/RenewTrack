"""US-10: items from an industry template (RT-217)."""

import re

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, open_page, row, sign_in

pytestmark = pytest.mark.critical


def test_add_items_from_a_template(page: Page, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    maya = workspace.member("Maya Manager", "manager", clinic)
    sign_in(page, maya)
    page.goto("/onboarding")
    page.get_by_role("link", name="Choose items for Clinic").click()
    expect(heading(page, "Clinic / Diagnostic lab")).to_be_visible()
    page.get_by_label("Expiry date of Fire safety certificate").fill("2099-03-31")
    page.get_by_label("Expiry date of Equipment calibration").fill("2020-01-15")
    page.get_by_label("Expiry date of Pollution control consent").fill("2099-01-01")
    page.get_by_label("Pollution control consent", exact=True).uncheck()
    page.get_by_role("button", name="Add 2 items").click()
    expect(page.get_by_role("status")).to_contain_text("2 items were added at Main Clinic.")
    page.get_by_role("link", name="View items").click()
    expect(page).to_have_url(re.compile("/items"))
    expect(heading(page, "All items (2)")).to_be_visible()
    expect(row(page, "Equipment calibration")).to_contain_text("Expired")
    expect(row(page, "Fire safety certificate")).to_be_visible()
    expect(row(page, "Pollution control consent")).to_have_count(0)

    # The template now knows what is there.
    page.goto("/onboarding")
    page.get_by_role("link", name="Choose items for School").click()
    expect(heading(page, "School / Coaching center")).to_be_visible()
    expect(row(page, "Fire safety certificate")).to_contain_text("already has this item")
    open_page(page, "Dashboard")
    expect(page.get_by_text("Equipment calibration").first).to_be_visible()
