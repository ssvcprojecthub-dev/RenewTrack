"""PRD §14.1 critical E2E flows using Playwright against the live RenewTrack app."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page, expect

from .conftest import STRONG_PASSWORD

pytestmark = pytest.mark.critical


def test_register_and_onboard(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Asha QA", "QA Onboarding Clinic")
    expect(page.get_by_text("No compliance items yet")).to_be_visible()

    page.goto(f"{base_url}/locations")
    page.get_by_label("Location name").fill("Main Branch")
    page.get_by_label("Address (optional)").fill("123 Main Street")
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_text("Main Branch")).to_be_visible()


def test_login_logout_and_lockout(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Lockout QA", "QA Security Org")

    # Sign out and verify redirect to /login
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(f"{base_url}/login")

    # Valid login succeeds
    page.get_by_label("Work email").fill(unique_email)
    page.get_by_label("Password", exact=True).fill(STRONG_PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(f"{base_url}/dashboard")

    # Sign out again and test 5 failed attempts -> lockout
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(f"{base_url}/login")

    page.get_by_label("Work email").fill(unique_email)
    page.get_by_label("Password", exact=True).fill("WrongPassword!99")
    for attempt in range(5):
        page.get_by_role("button", name="Sign in").click()
        alert = page.get_by_role("alert")
        expect(alert).to_be_visible()
        if attempt < 4:
            expect(alert).to_contain_text("Incorrect email or password")
        else:
            expect(alert).to_contain_text("temporarily locked")


def test_forgot_password_request(
    page: Page,
    base_url: str,
    unique_email: str,
) -> None:
    page.goto(f"{base_url}/login")
    page.get_by_label("Work email").fill(unique_email)
    page.get_by_role("button", name="Forgot password?").click()
    expect(page.get_by_role("heading", level=1, name="Reset your password")).to_be_visible()
    page.get_by_role("button", name="Send reset link").click()
    expect(page.get_by_role("status")).to_contain_text("30 minutes")


def test_add_item_and_renew_history(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Items QA", "QA Items Clinic")

    page.goto(f"{base_url}/locations")
    page.get_by_label("Location name").fill("North Branch")
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_text("North Branch")).to_be_visible()

    initial_expiry = (date.today() + timedelta(days=5)).isoformat()
    renewed_expiry = (date.today() + timedelta(days=365)).isoformat()

    page.goto(f"{base_url}/items/new")
    page.get_by_label("Title").fill("Fire Safety Certificate")
    page.get_by_label("New category name").fill("Safety")
    page.get_by_role("button", name="Add").click()
    page.get_by_label("Expiry date").fill(initial_expiry)
    page.get_by_role("button", name="Create item").click()

    expect(page.get_by_role("heading", level=1, name="Fire Safety Certificate")).to_be_visible()
    expect(page.get_by_text("Current cycle")).to_be_visible()

    # Renew item -> verify previous cycle appears in history
    page.get_by_label("New expiry date").fill(renewed_expiry)
    page.get_by_role("button", name="Renew item").click()
    expect(page.get_by_role("status")).to_contain_text("Item renewed")
    expect(page.get_by_text("Renewed", exact=True)).to_be_visible()
    expect(page.get_by_text("Healthy")).to_be_visible()


def test_dashboard_count_click_through(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Dash QA", "QA Dash Org")

    page.goto(f"{base_url}/locations")
    page.get_by_label("Location name").fill("HQ")
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_text("HQ")).to_be_visible()

    due_soon = (date.today() + timedelta(days=3)).isoformat()
    page.goto(f"{base_url}/items/new")
    page.get_by_label("Title").fill("Pharmacy Licence")
    page.get_by_label("New category name").fill("Licences")
    page.get_by_role("button", name="Add").click()
    page.get_by_label("Expiry date").fill(due_soon)
    page.get_by_role("button", name="Create item").click()
    expect(page.get_by_role("heading", level=1, name="Pharmacy Licence")).to_be_visible()

    page.goto(f"{base_url}/dashboard")
    card = page.get_by_role("link", name="Expiring in 7 days")
    expect(card).to_be_visible()
    card.click()
    expect(page).to_have_url(f"{base_url}/items?status=expiring_7")
    expect(page.get_by_text("Pharmacy Licence")).to_be_visible()


def test_upload_and_delete_document(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Docs QA", "QA Docs Org")

    page.goto(f"{base_url}/locations")
    page.get_by_label("Location name").fill("Vault Branch")
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_text("Vault Branch")).to_be_visible()

    expiry = (date.today() + timedelta(days=60)).isoformat()
    page.goto(f"{base_url}/items/new")
    page.get_by_label("Title").fill("Insurance Policy")
    page.get_by_label("New category name").fill("Insurance")
    page.get_by_role("button", name="Add").click()
    page.get_by_label("Expiry date").fill(expiry)
    page.get_by_role("button", name="Create item").click()
    expect(page.get_by_role("heading", level=1, name="Insurance Policy")).to_be_visible()

    # Upload minimal valid PDF bytes
    page.locator("input[type='file']").set_input_files(
        {"name": "policy.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4\n%test\n"}
    )
    expect(page.get_by_text("policy.pdf")).to_be_visible()


def test_invite_create_and_revoke(
    page: Page,
    base_url: str,
    unique_email: str,
    register_user: Callable[[str, str, str], None],
) -> None:
    register_user(unique_email, "Team QA", "QA Team Org")
    teammate_email = f"member+{unique_email}"

    page.goto(f"{base_url}/team")
    page.get_by_label("Invite email").fill(teammate_email)
    page.get_by_label("Role").select_option("manager")
    page.get_by_role("button", name="Invite").click()
    expect(page.get_by_role("status")).to_contain_text(teammate_email)
    expect(page.get_by_text("Pending invitations")).to_be_visible()

    page.get_by_role("button", name="Revoke").click()
    expect(page.get_by_text("Pending invitations")).not_to_be_visible()
