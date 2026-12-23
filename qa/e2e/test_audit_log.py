"""US-26: who did what, and when (RT-323)."""

import re

from playwright.sync_api import Page, expect
from support import PASSWORD, Workspace, heading, menu, open_page, row, sign_in


def test_an_owner_finds_who_changed_an_item(page: Page, workspace: Workspace) -> None:
    here = workspace.location("Main Clinic")
    maya = workspace.member("Maya Manager", "manager", here)
    workspace.item("Fire permit", here, maya)
    items = workspace.call("GET", "/items", by=maya)["data"]
    workspace.call("PATCH", f"/items/{items[0]['id']}", by=maya, title="Fire safety permit")
    sign_in(page, workspace.owner)
    open_page(page, "Audit log")
    expect(heading(page, "Audit log")).to_be_visible()
    edited = row(page, "Maya Manager edited an item")
    expect(edited).to_contain_text("Title: “Fire permit” → “Fire safety permit”")
    expect(row(page, "Olivia Owner signed in").first).to_be_visible()

    page.get_by_label("Person").select_option("Maya Manager")
    expect(page).to_have_url(re.compile("actor_user_id="))
    expect(row(page, "Olivia Owner")).to_have_count(0)
    page.get_by_label("About").select_option("Items")
    expect(page.get_by_role("status")).to_have_text("Showing 1–1 of 1")
    page.reload()  # the filters are in the address
    expect(page.get_by_role("status")).to_have_text("Showing 1–1 of 1")
    page.get_by_label("To", exact=True).fill("2020-01-01")
    page.get_by_label("To", exact=True).press("Enter")
    expect(page.get_by_text("Nothing matches these filters.")).to_be_visible()
    page.get_by_role("link", name="Clear filters").click()
    edited.get_by_role("link", name="Fire safety permit").click()
    expect(heading(page, "Fire safety permit")).to_be_visible()


def test_others_do_not_see_the_log(page: Page, workspace: Workspace) -> None:
    here = workspace.location("Main Clinic")
    sign_in(page, workspace.member("Maya Manager", "manager", here))
    expect(menu(page).get_by_role("link", name="Audit log")).to_have_count(0)
    page.goto("/audit")
    expect(heading(page, "Audit log")).to_have_count(0)
    expect(page.get_by_role("main").get_by_role("heading").first).to_be_visible()


def test_the_visitors_address_is_recorded_not_the_proxys(workspace: Workspace) -> None:
    """The tests reach the proxy from 127.0.0.1. An address a visitor makes up is ignored."""
    owner = workspace.owner
    r = workspace.request.post(
        "/api/v1/auth/login",
        data={"email": owner.email, "password": PASSWORD},
        headers={"X-Forwarded-For": "203.0.113.7"},
    )
    assert r.ok
    entries = workspace.call("GET", "/audit?action=auth.login", by=owner)["data"]
    assert [e["ip"] for e in entries] == ["127.0.0.1", "127.0.0.1"]
