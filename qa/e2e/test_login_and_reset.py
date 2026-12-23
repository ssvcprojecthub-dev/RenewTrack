"""US-02: sign in, get locked out, and choose a new password (RT-154).

Signing out is covered in test_sessions.py.
"""

import re
from collections.abc import Callable

import pytest
from playwright.sync_api import BrowserContext, Page, expect
from support import (
    PASSWORD,
    Mailbox,
    Workspace,
    fill_sign_in,
    heading,
    menu,
    new_email,
    sign_in,
)

pytestmark = pytest.mark.critical
NEW_PASSWORD = f"New-{PASSWORD}"


def ask_for_link(page: Page, email: str) -> None:
    page.goto("/login")
    page.get_by_role("button", name="Forgot password?").click()
    page.get_by_label("Work email").fill(email)
    page.get_by_role("button", name="Send reset link").click()
    expect(page.get_by_role("status")).to_contain_text(f"If an account exists for {email}")


def choose_password(page: Page, link: str, password: str) -> None:
    page.goto(link)
    page.get_by_role("textbox", name="New password").fill(password)
    page.get_by_role("button", name="Update password").click()


def test_a_locked_out_person_gets_back_in_with_a_new_password(
    page: Page,
    new_context: Callable[..., BrowserContext],
    workspace: Workspace,
    mailbox: Mailbox,
) -> None:
    owner = workspace.owner
    elsewhere = new_context().new_page()
    sign_in(elsewhere, owner)

    page.goto("/locations")  # signed out, so this leads to sign-in and later back here
    alert = page.get_by_role("alert")
    for attempt in range(5):
        with page.expect_response(re.compile("/auth/login")):
            fill_sign_in(page, owner.email, "Wrong-password-1")
        locked = attempt == 4
        expect(alert).to_contain_text("temporarily locked" if locked else "Incorrect email")
    fill_sign_in(page, owner.email)
    expect(alert).to_contain_text("temporarily locked")
    expect(menu(page)).to_have_count(0)

    ask_for_link(page, owner.email)
    link = mailbox.link(owner.email, "reset-password")
    choose_password(page, link, "onlylowercase")
    expect(alert).to_contain_text("at least 3 of")
    choose_password(page, link, NEW_PASSWORD)
    expect(page.get_by_role("status")).to_contain_text("Your password has been updated")

    # Sessions that were open before the reset are over.
    elsewhere.reload()
    expect(elsewhere.get_by_label("Work email")).to_be_visible()

    page.get_by_role("link", name="Back to sign in").click()
    fill_sign_in(page, owner.email, NEW_PASSWORD)
    expect(menu(page)).to_be_visible()

    choose_password(page, link, PASSWORD)
    expect(alert).to_contain_text("invalid or has expired")


def test_asking_for_a_link_looks_the_same_without_an_account(page: Page) -> None:
    ask_for_link(page, new_email("nobody"))
    page.get_by_role("button", name="Back to sign in").click()
    expect(heading(page, "Welcome back")).to_be_visible()


def test_sign_in_returns_to_the_page_that_was_asked_for(page: Page, workspace: Workspace) -> None:
    page.goto("/locations")
    fill_sign_in(page, workspace.owner.email)
    expect(heading(page, "Locations")).to_be_visible()


def test_changing_the_password_while_signed_in(
    page: Page, new_context: Callable[..., BrowserContext], workspace: Workspace
) -> None:
    owner = workspace.owner
    sign_in(page, owner)
    elsewhere = new_context().new_page()
    sign_in(elsewhere, owner)

    refreshes = []
    page.on("request", lambda r: refreshes.append(r) if "/auth/refresh" in r.url else None)
    page.get_by_role("link", name="Account and password settings").click()
    page.get_by_role("textbox", name="Current password").fill("Wrong-password-1")
    page.get_by_role("textbox", name="New password", exact=True).fill(NEW_PASSWORD)
    page.get_by_role("textbox", name="Confirm new password").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Update password").click()
    expect(page.get_by_role("alert")).to_contain_text("Current password is incorrect")
    assert not refreshes  # a typo is not an expired session

    page.get_by_role("textbox", name="Current password").fill(PASSWORD)
    page.get_by_role("button", name="Update password").click()
    expect(page.get_by_role("status")).to_contain_text("Your password has been updated")

    page.reload()
    expect(menu(page)).to_be_visible()
    elsewhere.reload()
    expect(elsewhere.get_by_label("Work email")).to_be_visible()
    fill_sign_in(elsewhere, owner.email, NEW_PASSWORD)
    expect(menu(elsewhere)).to_be_visible()
