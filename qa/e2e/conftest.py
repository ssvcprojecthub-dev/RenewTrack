"""Shared Playwright fixtures. Test users are created per run with synthetic data only."""

from __future__ import annotations

import uuid
from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

STRONG_PASSWORD = "QaStr0ng-Password!1"


@pytest.fixture
def unique_email() -> str:
    return f"qa+{uuid.uuid4().hex[:10]}@example.test"


@pytest.fixture
def register_user(page: Page, base_url: str) -> Callable[[str, str, str], None]:
    """Register a fresh organization + owner through the UI and wait for /dashboard."""

    def _register(email: str, name: str = "QA Owner", org_name: str = "QA Clinic") -> None:
        page.goto(f"{base_url}/register")
        page.get_by_label("Organization name").fill(org_name)
        page.get_by_label("Your name").fill(name)
        page.get_by_label("Work email").fill(email)
        page.get_by_label("Password", exact=True).fill(STRONG_PASSWORD)
        page.get_by_role("button", name="Create account").click()
        expect(page).to_have_url(f"{base_url}/dashboard")

    return _register
