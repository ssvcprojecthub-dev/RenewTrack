"""Helpers for the browser tests: read emails, prepare data through the API, sign in.

Tests drive the browser for what they check, and use the API to get to that point.
All people and organizations are synthetic and new for each test.

The API allows 30 sign-ins a minute per address, and all tests share one address, so prefer
people who are signed in already (``Workspace.join``) over signing in again.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from playwright.sync_api import APIRequestContext, Locator, Page, expect

PASSWORD = "Synthetic-Passw0rd"
API = "/api/v1"


def new_email(who: str) -> str:
    return f"{who}-{uuid4().hex[:10]}@example.com"


class Mailbox:
    """Emails caught by Mailpit."""

    def __init__(self, request: APIRequestContext, url: str) -> None:
        self.request, self.url = request, url

    def link(self, to: str, page: str, *, number: int = 1) -> str:
        """The link to ``page`` in the ``number``-th such email sent to this address."""
        deadline = time.monotonic() + 10
        while True:
            links = self._links(to, page)
            if len(links) >= number:
                return links[number - 1]
            assert time.monotonic() < deadline, f"{len(links)} emails with a {page} link to {to}"
            time.sleep(0.2)

    def _links(self, to: str, page: str) -> list[str]:
        found = self.request.get(f"{self.url}/api/v1/search", params={"query": f'to:"{to}"'})
        texts = [
            self.request.get(f"{self.url}/api/v1/message/{m['ID']}").json()["Text"]
            for m in reversed(found.json()["messages"])  # oldest first
        ]
        matches = [re.search(rf"https?://\S+/{page}\?token=\S+", text) for text in texts]
        return [m[0] for m in matches if m]


def token_in(link: str) -> str:
    return link.split("token=")[1]


@dataclass
class Person:
    name: str
    email: str
    token: str


class Workspace:
    """A new organization with a confirmed owner."""

    def __init__(self, request: APIRequestContext, mailbox: Mailbox) -> None:
        self.request, self.mailbox = request, mailbox
        self.name = f"Org {uuid4().hex[:6]}"
        email = new_email("owner")
        self.call(
            "POST",
            "/auth/register",
            organization_name=self.name,
            name="Olivia Owner",
            email=email,
            password=PASSWORD,
            timezone="UTC",
        )
        link = mailbox.link(email, "verify-email")
        self.call("POST", "/auth/verify-email", token=token_in(link))
        session = self.call("POST", "/auth/login", email=email, password=PASSWORD)
        self.owner = Person("Olivia Owner", email, session["access_token"])

    def call(self, method: str, path: str, *, by: Person | None = None, **body: Any) -> Any:
        headers = {"Authorization": f"Bearer {by.token}"} if by else {}
        r = self.request.fetch(API + path, method=method, headers=headers, data=body or None)
        assert r.ok, f"{method} {path}: {r.status} {r.text()}"
        return r.json() if r.body() else None

    def location(self, name: str) -> str:
        return self.call("POST", "/locations", by=self.owner, name=name, timezone="UTC")["id"]

    def invite(self, role: str, *location_ids: str) -> tuple[str, str]:
        """Invite someone; returns their address and the link they were sent."""
        email = new_email(role)
        locations = list(location_ids)
        self.call(
            "POST", "/org/invites", by=self.owner, email=email, role=role, location_ids=locations
        )
        return email, self.mailbox.link(email, "accept-invite")

    def member(self, name: str, role: str, *location_ids: str) -> Person:
        email, link = self.invite(role, *location_ids)
        session = self.call(
            "POST", "/auth/invites/accept", token=token_in(link), name=name, password=PASSWORD
        )
        return Person(name, email, session["access_token"])

    def item(self, title: str, location_id: str, responsible: Person) -> None:
        category = self.call("POST", "/items/categories", by=self.owner, name="Permits")
        self.call(
            "POST",
            "/items",
            by=self.owner,
            title=title,
            location_id=location_id,
            category_id=category["id"],
            responsible_user_id=self.call("GET", "/org/me", by=responsible)["user_id"],
            expiry_date="2099-01-01",
            cycle_type="yearly",
        )


def fill_sign_in(page: Page, email: str, password: str = PASSWORD) -> None:
    page.get_by_label("Work email").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()


def sign_in(page: Page, person: Person) -> None:
    page.goto("/login")
    fill_sign_in(page, person.email)
    expect(menu(page)).to_be_visible()


def join(page: Page, link: str, name: str) -> None:
    """Accept an invitation in the browser, which also signs in."""
    page.goto(link)
    page.get_by_label("Your name").fill(name)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Join").click()
    expect(menu(page)).to_be_visible()


def menu(page: Page) -> Locator:
    return page.get_by_role("navigation", name="Main")


def open_page(page: Page, name: str) -> None:
    """Use the menu: loading a URL would sign out, as the session is only kept in memory."""
    menu(page).get_by_role("link", name=name, exact=True).click()


def heading(page: Page, name: str) -> Locator:
    return page.get_by_role("heading", name=name, level=1)


def row(page: Page, text: str) -> Locator:
    """The list entry that mentions this text."""
    return page.get_by_role("main").get_by_role("listitem").filter(has_text=text)
