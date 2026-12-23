"""Shared Playwright fixtures. Test users are created per test with synthetic data only."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import psycopg
import pytest
import redis
from playwright.sync_api import APIRequestContext, Playwright
from support import Mailbox, Person, Workspace


@pytest.fixture(autouse=True)
def fresh_sign_in_limit() -> None:
    """All tests share one address, so without this they would use up each other's sign-ins."""
    if url := os.environ.get("E2E_REDIS_URL"):
        with redis.from_url(url) as store:
            for key in store.scan_iter("auth_rl:login:ip:*"):
                store.delete(key)


@pytest.fixture
def request_context(playwright: Playwright, base_url: str) -> Iterator[APIRequestContext]:
    context = playwright.request.new_context(base_url=base_url)
    yield context
    context.dispose()


@pytest.fixture
def mailbox(request_context: APIRequestContext) -> Mailbox:
    return Mailbox(request_context, os.environ.get("MAILPIT_URL", "http://localhost:8025"))


@pytest.fixture
def workspace(request_context: APIRequestContext, mailbox: Mailbox) -> Workspace:
    """On the free plan: one location, three people."""
    return Workspace(request_context, mailbox)


@pytest.fixture
def notify() -> Callable[[Person, str, str], None]:
    """Put a reminder about an item in someone's inbox. The worker, which does this, is not
    running here; its own tests are in backend/tests/api/test_notifications.py."""
    url = os.environ.get("E2E_DATABASE_URL")
    if not url:
        pytest.skip("needs E2E_DATABASE_URL; use `make e2e`")

    def run(person: Person, item: str, message: str) -> None:
        with psycopg.connect(url) as db:
            done = db.execute(
                "INSERT INTO notifications (id, organization_id, user_id, item_id, kind, message)"
                " SELECT gen_random_uuid(), i.organization_id, u.id, i.id, 'reminder', %s"
                " FROM compliance_items i JOIN memberships m USING (organization_id)"
                " JOIN users u ON u.id = m.user_id WHERE i.title = %s AND u.email = %s",
                [message, item, person.email],
            )
            assert done.rowcount == 1

    return run


@pytest.fixture
def upgrade() -> Callable[[Workspace], None]:
    """Move an organization to the Pro plan. There is no way to pay yet, so in the database."""
    url = os.environ.get("E2E_DATABASE_URL")
    if not url:
        pytest.skip("needs E2E_DATABASE_URL; use `make e2e`")

    def run(workspace: Workspace) -> None:
        with psycopg.connect(url) as db:
            done = db.execute(
                "UPDATE organizations SET plan = 'pro' WHERE name = %s", [workspace.name]
            )
            assert done.rowcount == 1

    return run
