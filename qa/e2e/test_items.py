"""US-06: add an item, see its status and what happened to it (RT-188)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import BrowserContext, Page, expect
from support import Workspace, heading, join, open_page, sign_in

pytestmark = pytest.mark.critical


def in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def test_add_an_item_from_scratch(page: Page, workspace: Workspace) -> None:
    workspace.location("Main Clinic")
    sign_in(page, workspace.owner)
    page.goto("/items/new")
    create = page.get_by_role("button", name="Create item")

    # The only location and the person adding the item are filled in already.
    expect(page.get_by_label("Location")).to_have_js_property("selectedIndex", 1)
    create.click()
    title = page.get_by_label("Title")
    expect(title).to_be_focused()
    expect(title).to_have_accessible_description("Enter a title of at least 2 characters.")
    title.fill("Fire Safety Certificate")
    page.get_by_label("New category name").fill("Fire safety")
    page.get_by_role("button", name="Add category").click()
    expect(page.get_by_label("Category", exact=True)).not_to_have_value("")
    expiry = page.get_by_label("Expiry date")
    expiry.fill(in_days(5))
    issued = page.get_by_label("Issue date (optional)")
    issued.fill(in_days(5))
    create.click()
    expect(issued).to_have_accessible_description("The issue date must be before the expiry date.")
    issued.fill(in_days(-360))
    page.get_by_label("Renewal cycle").select_option("custom")
    page.get_by_label("Days between renewals").fill("365")
    upcoming = datetime.now(UTC).date() + timedelta(days=5 + 365)
    suggested = f"{upcoming.day} {upcoming:%b %Y}"
    expect(page.get_by_role("main")).to_contain_text(f"{suggested} is suggested")
    page.get_by_label("Reference number (optional)").fill("FSC/2026/0042")
    create.click()

    expect(heading(page, "Fire Safety Certificate")).to_be_visible()
    expect(page.get_by_role("status")).to_contain_text("Item added")
    overview = page.get_by_role("tabpanel", name="Overview")
    for text in (
        "Expiring in 7",
        "Every 365 days",
        suggested,
        "Main Clinic",
        "Fire safety",
        "Olivia Owner",
    ):
        expect(overview).to_contain_text(text, ignore_case=True)
    # The renewal page, the item page and the API agree on the suggestion (US-08).
    page.get_by_role("link", name="Renew", exact=True).click()
    expect(page.get_by_label("New expiry date")).to_have_value(upcoming.isoformat())
    page.get_by_role("link", name="Cancel").click()
    page.get_by_role("tab", name="Renewal history").click()
    expect(page.get_by_role("list", name="Renewal history")).to_contain_text("Current cycle")

    page.get_by_role("link", name="Edit").click()
    title.fill("Fire certificate")
    page.get_by_role("button", name="Save changes").click()
    expect(heading(page, "Fire certificate")).to_be_visible()
    page.get_by_role("tab", name="Activity").click()
    entries = page.get_by_role("list", name="Activity").get_by_role("listitem")
    expect(entries).to_have_count(2)
    expect(entries.first).to_contain_text("“Fire Safety Certificate” → “Fire certificate”")
    expect(entries.last).to_contain_text("Olivia Owner added this item")

    open_page(page, "Items")
    expect(page.get_by_role("link", name="Fire certificate").first).to_be_visible()


def test_staff_add_their_own_items_and_viewers_none(
    page: Page,
    new_context: Callable[..., BrowserContext],
    workspace: Workspace,
) -> None:
    clinic = workspace.location("Main Clinic")
    workspace.item("Lift permit", clinic, workspace.owner)
    _, link = workspace.invite("staff", clinic)
    join(page, link, "Sam Staff")
    page.goto("/items/new")
    people = page.get_by_label("Responsible person").get_by_role("option")
    expect(people).to_have_count(2)  # "Choose a person" and themselves
    page.get_by_label("Title").fill("First aid training")
    page.get_by_label("Category", exact=True).select_option(label="Permits")
    page.get_by_label("Expiry date").fill(in_days(-1))
    page.get_by_role("button", name="Create item").click()
    expect(heading(page, "First aid training")).to_be_visible()
    expect(page.get_by_role("main")).to_contain_text("Expired yesterday")
    expect(page.get_by_role("tab", name="Activity")).to_have_count(0)

    _, link = workspace.invite("viewer", clinic)
    viewer = new_context().new_page()
    join(viewer, link, "Vera Viewer")
    viewer.goto("/items/new")
    expect(viewer.get_by_label("Title")).to_have_count(0)
    open_page(viewer, "Items")
    viewer.get_by_role("link", name="First aid training").first.click()
    expect(heading(viewer, "First aid training")).to_be_visible()
    expect(viewer.get_by_role("link", name="Edit")).to_have_count(0)


def test_edit_and_archive_an_item(page: Page, workspace: Workspace) -> None:
    """US-07 (RT-194)."""
    clinic = workspace.location("Main Clinic")
    workspace.item("Lift permit", clinic, workspace.owner)
    sign_in(page, workspace.owner)
    open_page(page, "Items")
    page.get_by_role("link", name="Lift permit").first.click()

    page.get_by_role("link", name="Edit").click()
    page.get_by_label("Notes (optional)").fill("Ask Ravi for the key")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("status")).to_contain_text("Your changes were saved")
    expect(page.get_by_role("main")).to_contain_text("Ask Ravi for the key")

    page.get_by_role("button", name="Archive").click()
    dialog = page.get_by_role("dialog", name="Archive Lift permit?")
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).to_have_count(0)
    page.get_by_role("button", name="Archive").click()
    dialog.get_by_role("button", name="Archive").click()
    expect(page.get_by_role("status")).to_contain_text("Item archived")
    expect(page.get_by_role("link", name="Renew", exact=True)).to_have_count(0)

    open_page(page, "Items")
    expect(page.get_by_text("No items yet.")).to_be_visible()
    # Its state is in the address, so it changes just after the click. check() would not wait.
    show_archived = page.get_by_role("checkbox", name="Show archived items")
    show_archived.click()
    expect(show_archived).to_be_checked()
    expect(page.get_by_role("link", name="Lift permit").first).to_be_visible()
    open_page(page, "Dashboard")
    page.get_by_role("link", name="Archived").first.click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Archived (1)")
    page.get_by_role("link", name="Lift permit").first.click()

    page.get_by_role("button", name="Unarchive").click()
    expect(page.get_by_role("status")).to_contain_text("Item unarchived")
    open_page(page, "Items")
    expect(page.get_by_role("link", name="Lift permit").first).to_be_visible()
