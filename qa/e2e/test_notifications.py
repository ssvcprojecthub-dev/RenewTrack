"""US-22: the bell, its panel and the notifications page (RT-299)."""

import pytest
from playwright.sync_api import Page, expect
from support import Workspace, heading, open_page, sign_in

pytestmark = pytest.mark.critical


def test_notifications(page: Page, workspace: Workspace, notify) -> None:
    clinic = workspace.location("Main Clinic")
    sam = workspace.member("Sam Staff", "staff", clinic)
    for title in ("Fire permit", "Lift permit", "Trade licence"):
        workspace.item(title, clinic, sam)
        notify(sam, title, f"“{title}” at Main Clinic expires on 1 January 2099.")
    sign_in(page, sam)

    banner = page.get_by_role("banner")
    banner.get_by_role("button", name="Notifications, 3 unread").click()
    panel = page.get_by_role("region", name="Latest notifications")
    expect(panel.get_by_role("listitem")).to_have_count(3)
    panel.get_by_role("listitem").filter(has_text="Fire permit").get_by_role("link").click()
    expect(heading(page, "Fire permit")).to_be_visible()
    expect(panel).not_to_be_visible()
    expect(banner.get_by_role("button", name="Notifications, 2 unread")).to_be_visible()

    # Archiving an item settles its reminders.
    items = workspace.call("GET", "/items?q=Lift", by=sam)["data"]
    workspace.call("POST", f"/items/{items[0]['id']}/archive", by=sam)
    open_page(page, "Notifications")
    page.reload()
    main = page.get_by_role("main")
    expect(main.get_by_role("button", name="Mark read", exact=True)).to_have_count(1)
    main.get_by_role("button", name="Mark all read").click()
    expect(main.get_by_role("button", name="Mark all read")).not_to_be_visible()
    expect(banner.get_by_role("button", name="Notifications", exact=True)).to_be_visible()
    expect(page.get_by_role("status")).to_have_text("Showing 1–3 of 3")

    # Nobody else sees them.
    page.context.clear_cookies()
    sign_in(page, workspace.owner)
    open_page(page, "Notifications")
    expect(main).to_contain_text("You're all caught up")
