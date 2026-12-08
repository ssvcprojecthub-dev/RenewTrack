"""Tenant isolation suite (PRD §9.3, ADR-0004) — must pass to merge.

For every route that takes a resource ID, a user of Org B requesting Org A's
resource must get 404 (never 200, never 403 — no existence leak).

Fixtures `org_a`, `org_b`, and `client_for` are provided by
tests/isolation/conftest.py once the auth flow lands in Sprint 1.
"""

import pytest

pytestmark = [pytest.mark.db, pytest.mark.isolation]

ID_ROUTES = [
    ("GET", "/api/v1/items/{item_id}"),
    ("PATCH", "/api/v1/items/{item_id}"),
    ("POST", "/api/v1/items/{item_id}/renew"),
    ("POST", "/api/v1/items/{item_id}/archive"),
    ("POST", "/api/v1/items/{item_id}/documents"),
    ("GET", "/api/v1/documents/{document_id}"),
    ("DELETE", "/api/v1/documents/{document_id}"),
    ("PATCH", "/api/v1/locations/{location_id}"),
    ("DELETE", "/api/v1/locations/{location_id}"),
    ("PATCH", "/api/v1/org/members/{member_id}"),
    ("PATCH", "/api/v1/notifications/{notification_id}/read"),
]


@pytest.mark.parametrize(("method", "path"), ID_ROUTES)
def test_foreign_ids_are_not_found(method: str, path: str) -> None:
    pytest.skip("Enable in Sprint 1 once auth + factories exist (owner: QA)")
