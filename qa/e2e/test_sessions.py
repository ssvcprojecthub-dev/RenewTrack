"""US-02: people stay signed in until they sign out."""

import re

from playwright.sync_api import Page, Route, expect

from support import Workspace, heading, menu, open_page, sign_in


def test_reloading_and_new_tabs_stay_signed_in_until_sign_out(
    page: Page, workspace: Workspace
) -> None:
    sign_in(page, workspace.owner)
    open_page(page, "Locations")
    page.reload()
    expect(heading(page, "Locations")).to_be_visible()

    # Tabs that start together must not use the same refresh token twice.
    tabs = [page.context.new_page() for _ in range(4)]
    for tab in tabs:
        tab.goto("/team", wait_until="commit")
    for tab in tabs:
        expect(heading(tab, "Users & Roles")).to_be_visible()
    page.reload()
    expect(heading(page, "Locations")).to_be_visible()

    with page.expect_response(re.compile("/auth/logout")) as logout:
        page.get_by_role("button", name="Sign out").click()
    assert logout.value.status == 204
    expect(page.get_by_label("Work email")).to_be_visible()
    page.goto("/locations")
    expect(page.get_by_label("Work email")).to_be_visible()
    tabs[0].reload()
    expect(tabs[0].get_by_label("Work email")).to_be_visible()


def test_an_expired_access_token_is_replaced_without_losing_work(
    page: Page, workspace: Workspace
) -> None:
    sign_in(page, workspace.owner)
    open_page(page, "Locations")
    page.get_by_role("button", name="Add location").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Location name").fill("Harbour Clinic")

    refused = []

    def expire(route: Route) -> None:
        """Send the first save with a token that the server refuses, as after 15 minutes."""
        if route.request.method != "POST" or refused:
            return route.continue_()
        refused.append(route.request.url)
        return route.continue_(headers={**route.request.headers, "authorization": "Bearer old"})

    page.route("**/api/v1/locations", expire)
    dialog.get_by_role("button", name="Add location").click()
    expect(page.get_by_role("status")).to_contain_text("Harbour Clinic was added")
    assert len(refused) == 1
    expect(menu(page)).to_be_visible()
