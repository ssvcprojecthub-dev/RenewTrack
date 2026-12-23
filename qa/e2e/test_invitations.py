"""US-03: invite people, who join with the role they were given (RT-161)."""

from collections.abc import Callable

import pytest
from playwright.sync_api import BrowserContext, Page, expect
from support import Mailbox, Workspace, heading, join, menu, new_email, open_page, row, sign_in

pytestmark = pytest.mark.critical


def test_invited_person_joins_with_their_role(
    page: Page,
    new_context: Callable[..., BrowserContext],
    workspace: Workspace,
    mailbox: Mailbox,
) -> None:
    workspace.location("Main Clinic")
    email = new_email("sam")
    sign_in(page, workspace.owner)
    open_page(page, "Users & Roles")
    page.get_by_role("button", name="Invite someone").click()
    dialog = page.get_by_role("dialog", name="Invite someone")
    dialog.get_by_label("Email").fill(email)
    dialog.get_by_label("Role").select_option("staff")
    expect(dialog.get_by_label("Main Clinic")).to_be_checked()  # the only location
    dialog.get_by_role("button", name="Send invitation").click()
    expect(page.get_by_role("status")).to_contain_text(f"Invitation sent to {email}")
    expect(row(page, email)).to_contain_text("Expires")

    link = mailbox.link(email, "accept-invite")
    theirs = new_context().new_page()
    theirs.goto(link)
    expect(heading(theirs, f"Join {workspace.name}")).to_be_visible()
    expect(theirs.get_by_label("Email")).to_have_value(email)
    join(theirs, link, "Sam Staff")
    expect(menu(theirs).get_by_role("link", name="Items")).to_be_visible()
    for hidden in ("Users & Roles", "Locations", "Audit log", "Settings"):
        expect(menu(theirs).get_by_role("link", name=hidden)).to_have_count(0)

    # The link works once.
    theirs.goto(link)
    expect(theirs.get_by_role("alert")).to_be_visible()
    expect(theirs.get_by_role("button", name="Join")).to_have_count(0)

    sign_in(page, workspace.owner)  # lists are cached for a while, so start fresh
    open_page(page, "Users & Roles")
    expect(row(page, "Sam Staff")).to_contain_text("Main Clinic")
    expect(page.get_by_role("heading", name="Pending invitations")).to_have_count(0)


def test_resent_and_revoked_links_stop_working(
    page: Page,
    new_context: Callable[..., BrowserContext],
    workspace: Workspace,
    mailbox: Mailbox,
) -> None:
    email, first = workspace.invite("admin")
    theirs = new_context().new_page()
    sign_in(page, workspace.owner)
    open_page(page, "Users & Roles")
    page.get_by_role("button", name=f"Resend invitation to {email}").click()
    expect(page.get_by_role("status")).to_contain_text("The old link no longer works")
    second = mailbox.link(email, "accept-invite", number=2)
    theirs.goto(first)
    expect(theirs.get_by_role("alert")).to_be_visible()
    theirs.goto(second)
    expect(heading(theirs, f"Join {workspace.name}")).to_be_visible()

    page.get_by_role("button", name=f"Revoke invitation to {email}").click()
    expect(page.get_by_text(email)).to_have_count(0)
    theirs.goto(second)
    expect(theirs.get_by_role("alert")).to_be_visible()
