"""US-05: deactivate people, and hand their items to someone else (RT-175)."""

import re
from collections.abc import Callable

from playwright.sync_api import BrowserContext, Page, expect
from support import Workspace, fill_sign_in, join, menu, open_page, row, sign_in


def test_deactivating_blocks_the_person_and_hands_over_their_items(
    page: Page, new_context: Callable[..., BrowserContext], workspace: Workspace
) -> None:
    clinic = workspace.location("Main Clinic")
    sam = workspace.member("Sam Staff", "staff", clinic)
    workspace.item("Fire permit", clinic, sam)
    _, link = workspace.invite("manager", clinic)
    maya = new_context().new_page()
    join(maya, link, "Maya Manager")
    sams = new_context().new_page()
    sign_in(sams, sam)

    sign_in(page, workspace.owner)
    open_page(page, "Users & Roles")
    page.get_by_role("button", name="Deactivate Sam Staff").click()
    dialog = page.get_by_role("dialog", name="Deactivate Sam Staff?")
    heir = dialog.get_by_label("Main Clinic (1 item)")
    maya_option = heir.get_by_role("option", name="Maya Manager")
    heir.select_option(maya_option.get_attribute("value"))
    dialog.get_by_role("button", name="Deactivate").click()
    expect(page.get_by_role("status")).to_contain_text(
        "Sam Staff was deactivated. 1 item reassigned."
    )
    expect(row(page, "Sam Staff")).to_contain_text("Deactivated", ignore_case=True)

    # The open session ends, and signing in again is refused.
    open_page(sams, "Items")
    expect(sams.get_by_text("Fire permit")).to_have_count(0)
    expect(sams.get_by_role("alert")).to_contain_text("Your session has ended")
    fill_sign_in(sams, sam.email)
    expect(sams.get_by_role("alert")).to_contain_text(re.compile("incorrect|invalid", re.I))
    expect(menu(sams)).to_have_count(0)

    open_page(maya, "Items")
    maya.get_by_role("link", name="Fire permit").first.click()
    expect(maya.get_by_role("main")).to_contain_text("Maya Manager")


def test_items_can_be_reassigned_later_and_the_person_reactivated(
    page: Page, new_context: Callable[..., BrowserContext], workspace: Workspace
) -> None:
    clinic = workspace.location("Main Clinic")
    sam = workspace.member("Sam Staff", "staff", clinic)
    workspace.item("Fire permit", clinic, sam)
    sign_in(page, workspace.owner)
    open_page(page, "Users & Roles")

    deactivate = page.get_by_role("button", name="Deactivate Sam Staff")
    deactivate.click()
    page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
    deactivate.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Main Clinic (1 item)")).to_have_value("")
    dialog.get_by_role("button", name="Deactivate").click()
    expect(page.get_by_role("status")).to_have_text("Sam Staff was deactivated.")

    reassign = page.get_by_role("button", name="Reassign Sam Staff's items")
    reassign.click()
    dialog.get_by_label("Main Clinic (1 item)").select_option(
        label=f"Olivia Owner ({workspace.owner.email})"
    )
    dialog.get_by_role("button", name="Reassign").click()
    expect(page.get_by_role("status")).to_have_text("1 item reassigned.")
    reassign.click()
    expect(dialog).to_contain_text("They aren't responsible for any active items.")
    dialog.get_by_role("button", name="Cancel").click()

    page.get_by_role("button", name="Reactivate Sam Staff").click()
    expect(page.get_by_role("status")).to_contain_text("Sam Staff was reactivated")
    sign_in(new_context().new_page(), sam)
