"""WCAG 2.1 AA basics on key screens (PRD §9.4)."""

import pytest
from playwright.sync_api import Page

KEY_PAGES = ["/login", "/register"]  # extend with /dashboard, /items/new once auth fixtures exist


@pytest.mark.parametrize("path", KEY_PAGES)
def test_no_serious_axe_violations(page: Page, base_url: str, path: str) -> None:
    from axe_playwright_python.sync_playwright import Axe

    page.goto(f"{base_url}{path}")
    results = Axe().run(page)
    serious = [v for v in results.response["violations"] if v["impact"] in {"serious", "critical"}]
    assert not serious, results.generate_report()
