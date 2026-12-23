"""US-01: sign up and confirm the email address (RT-146)."""

import pytest
from playwright.sync_api import Page, expect
from support import PASSWORD, Mailbox, Workspace, fill_sign_in, heading, menu, new_email

pytestmark = pytest.mark.critical


def sign_up(page: Page, email: str, password: str = PASSWORD) -> None:
    page.goto("/register")
    page.get_by_label("Organization name").fill("Harbour Clinic")
    page.get_by_label("Your name").fill("Asha Rao")
    page.get_by_label("Work email").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Create account").click()


def test_sign_up_confirm_email_and_start_onboarding(page: Page, mailbox: Mailbox) -> None:
    email = new_email("asha")
    sign_up(page, email)
    expect(heading(page, "Check your inbox")).to_be_visible()
    expect(page.get_by_text(email)).to_be_visible()

    link = mailbox.link(email, "verify-email")
    page.goto(link)
    page.get_by_role("button", name="Confirm email").click()
    expect(heading(page, "Email confirmed")).to_be_visible()
    page.get_by_role("link", name="Sign in").click()
    fill_sign_in(page, email)
    expect(heading(page, "Industry templates")).to_be_visible()
    # Whoever signs up is the owner, so the team page is theirs.
    expect(menu(page).get_by_role("link", name="Users & Roles")).to_be_visible()

    page.goto(link)
    page.get_by_role("button", name="Confirm email").click()
    expect(page.get_by_role("alert")).to_be_visible()


def test_signing_in_needs_a_confirmed_email_and_only_the_newest_link_works(
    page: Page, mailbox: Mailbox
) -> None:
    email = new_email("asha")
    sign_up(page, email)
    expect(heading(page, "Check your inbox")).to_be_visible()

    page.goto("/login")
    fill_sign_in(page, email)
    expect(heading(page, "Check your inbox")).to_be_visible()
    page.get_by_role("button", name="Send the link again").click()
    expect(page.get_by_role("status")).to_contain_text("We sent a new link")

    newest = mailbox.link(email, "verify-email", number=2)
    page.goto(mailbox.link(email, "verify-email", number=1))
    page.get_by_role("button", name="Confirm email").click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.goto(newest)
    page.get_by_role("button", name="Confirm email").click()
    expect(heading(page, "Email confirmed")).to_be_visible()


def test_sign_up_explains_what_is_wrong(page: Page, workspace: Workspace) -> None:
    sign_up(page, new_email("asha"), password="short")
    expect(page.get_by_label("Password", exact=True)).to_have_attribute("aria-invalid", "true")
    expect(heading(page, "Create your organization")).to_be_visible()

    sign_up(page, workspace.owner.email)
    expect(page.get_by_role("alert")).to_contain_text("already exists")
