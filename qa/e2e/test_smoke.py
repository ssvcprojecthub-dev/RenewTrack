import pytest
from playwright.sync_api import Page, expect


@pytest.mark.smoke
def test_login_page_loads(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/login")
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()


@pytest.mark.smoke
def test_api_health(page: Page, base_url: str) -> None:
    r = page.request.get(f"{base_url}/api/v1/health")
    assert r.ok
