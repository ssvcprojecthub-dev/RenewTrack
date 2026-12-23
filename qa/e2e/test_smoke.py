"""Fast smoke checks for the RenewTrack login page and API health."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect


@pytest.mark.smoke
def test_login_page_loads(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/login")
    expect(page.get_by_role("heading", level=1, name="Welcome back")).to_be_visible()
    expect(page.get_by_label("Work email")).to_be_visible()
    expect(page.get_by_label("Password", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible()
    expect(page.get_by_role("button", name="Forgot password?")).to_be_visible()
    expect(page.get_by_role("link", name="Create your organization")).to_be_visible()


@pytest.mark.smoke
def test_api_health(page: Page, base_url: str) -> None:
    r = page.request.get(f"{base_url}/api/v1/health")
    assert r.ok
