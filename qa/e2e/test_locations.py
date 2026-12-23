"""US-04: add and edit locations, and choose who works where (RT-168)."""

from collections.abc import Callable

from playwright.sync_api import BrowserContext, Page, expect
from support import Workspace, open_page, row, sign_in


def test_add_edit_and_delete_a_location_on_the_free_plan(page: Page, workspace: Workspace) -> None:
    sign_in(page, workspace.owner)
    open_page(page, "Locations")
    add = page.get_by_role("button", name="Add location")
    add.click()
    dialog = page.get_by_role("dialog", name="Add a location")
    dialog.get_by_label("Location name").fill("Harbour Clinic")
    dialog.get_by_label("Address").fill("1 Quay Street")
    dialog.get_by_label("Time zone").select_option("Pacific/Auckland")
    dialog.get_by_role("button", name="Add location").click()
    expect(page.get_by_role("status")).to_contain_text("Harbour Clinic was added")
    expect(row(page, "Harbour Clinic")).to_contain_text("1 Quay Street · Pacific/Auckland")

    page.get_by_role("button", name="Edit Harbour Clinic").click()
    dialog = page.get_by_role("dialog", name="Edit location")
    expect(dialog.get_by_label("Time zone")).to_have_value("Pacific/Auckland")
    dialog.get_by_label("Location name").fill("City Clinic")
    dialog.get_by_label("Address").fill("")
    dialog.get_by_label("Time zone").select_option("Asia/Kolkata")
    dialog.get_by_role("button", name="Save changes").click()
    expect(row(page, "City Clinic")).to_contain_text("No address · Asia/Kolkata")

    add.click()
    dialog = page.get_by_role("dialog", name="Add a location")
    dialog.get_by_label("Location name").fill("Second Clinic")
    dialog.get_by_role("button", name="Add location").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Your plan allows 1 location")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    page.once("dialog", lambda confirmation: confirmation.accept())
    page.get_by_role("button", name="Delete City Clinic").click()
    expect(page.get_by_text("No locations yet")).to_be_visible()


def test_people_see_only_the_items_at_their_locations(
    page: Page,
    new_context: Callable[..., BrowserContext],
    workspace: Workspace,
    upgrade: Callable[[Workspace], None],
) -> None:
    upgrade(workspace)
    north, south = workspace.location("North"), workspace.location("South")
    workspace.item("North permit", north, workspace.owner)
    workspace.item("South permit", south, workspace.owner)
    sam = workspace.member("Sam Staff", "staff", north)
    theirs = new_context().new_page()
    sign_in(theirs, sam)
    open_page(theirs, "Items")
    expect(theirs.get_by_text("North permit").first).to_be_visible()
    expect(theirs.get_by_text("South permit")).to_have_count(0)

    sign_in(page, workspace.owner)
    open_page(page, "Users & Roles")
    page.get_by_role("button", name="Change locations for Sam Staff").click()
    dialog = page.get_by_role("dialog", name="Locations for Sam Staff")
    dialog.get_by_label("North").uncheck()
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.get_by_role("alert")).to_contain_text("at least one location")
    dialog.get_by_label("South").check()
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_role("status")).to_contain_text("Locations for Sam Staff were saved")
    expect(row(page, "Sam Staff")).to_contain_text("South")

    sign_in(theirs, sam)  # lists are cached for a while, so start fresh
    open_page(theirs, "Items")
    expect(theirs.get_by_text("South permit").first).to_be_visible()
    expect(theirs.get_by_text("North permit")).to_have_count(0)
