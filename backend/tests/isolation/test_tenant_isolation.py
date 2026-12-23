"""Tenant isolation suite (PRD §9.3, ADR-0004, RT-350) — must pass to merge.

Org B's owner has every permission in their own organization, so anything they can reach in
Org A is an isolation bug. A foreign ID must give the same 404 as an ID that does not exist:
never 200, and never 403, which would reveal that the row exists.

New endpoints are picked up from the OpenAPI schema: `test_every_id_route_is_covered` fails
until a route that takes an ID is added to ID_ROUTES.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DataError, DBAPIError

from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import SessionLocal, SystemSessionLocal, bind_tenant
from app.main import app

from .conftest import Org

pytestmark = [pytest.mark.db, pytest.mark.isolation]

API = "/api/v1"
ClientFor = Callable[[Org], TestClient]

UPLOAD = {"filename": "a.pdf", "content_type": "application/pdf", "size_bytes": 10}
ID_ROUTES: dict[tuple[str, str], dict[str, Any] | None] = {
    ("PATCH", "/org/members/{member_id}"): {"status": "deactivated"},
    ("GET", "/org/members/{member_id}/items"): None,
    ("POST", "/org/members/{member_id}/reassign"): {
        "assignments": [{"location_id": str(uuid4()), "member_id": str(uuid4())}]
    },
    ("DELETE", "/org/invites/{invite_id}"): None,
    ("POST", "/org/invites/{invite_id}/resend"): None,
    ("PATCH", "/locations/{location_id}"): {"name": "Taken over"},
    ("DELETE", "/locations/{location_id}"): None,
    ("GET", "/items/{item_id}"): None,
    ("PATCH", "/items/{item_id}"): {"title": "Taken over"},
    ("POST", "/items/{item_id}/renew"): {"new_expiry_date": "2030-01-01"},
    ("POST", "/items/{item_id}/acknowledge"): None,
    ("POST", "/items/{item_id}/archive"): None,
    ("POST", "/items/{item_id}/unarchive"): None,
    ("GET", "/items/{item_id}/history"): None,
    ("GET", "/items/{item_id}/reminder-rule"): None,
    ("PATCH", "/items/{item_id}/reminder-rule"): {"offsets_days": [5]},
    ("DELETE", "/items/{item_id}/reminder-rule"): None,
    ("GET", "/items/{item_id}/documents"): None,
    ("POST", "/items/{item_id}/documents"): UPLOAD,
    ("POST", "/documents/{document_id}/complete"): None,
    ("GET", "/documents/{document_id}"): None,
    ("GET", "/documents/{document_id}/link"): None,
    ("DELETE", "/documents/{document_id}"): None,
    ("PATCH", "/notifications/{notification_id}/read"): None,
}
# Templates are a catalogue shared by every organization, not tenant data.
GLOBAL_ID_ROUTES = {("GET", "/templates/{template_id}"), ("POST", "/templates/{template_id}/apply")}

READ_ROUTES = [
    "/org",
    "/org/me",
    "/org/members",
    "/org/invites",
    "/locations",
    "/items",
    "/items?include_archived=true&page_size=100",
    "/items/categories",
    "/items/export",
    "/dashboard/summary",
    "/calendar?month=2027-06",
    "/notifications",
    "/settings/reminders",
    "/audit?page_size=100",
]
PUBLIC_PREFIXES = ("/health", "/auth/")

TENANT_TABLES = sorted(
    m.class_.__tablename__
    for m in Base.registry.mappers
    if getattr(m.class_, "__tenant_scoped__", False)
)


def _operations() -> set[tuple[str, str]]:
    return {
        (method.upper(), path.removeprefix(API))
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }


def _snapshot(org: Org) -> dict[str, list[str]]:
    """Every row of an organization in every tenant table, as text."""
    with SystemSessionLocal() as s:
        return {
            table: sorted(
                s.scalars(
                    text(f"SELECT t::text FROM {table} t WHERE organization_id = :o"),
                    {"o": org.id},
                )
            )
            for table in TENANT_TABLES
        }


# ---------- Endpoints that take an ID ----------


def test_every_id_route_is_covered() -> None:
    with_id = {(m, p) for m, p in _operations() if "{" in p}
    assert with_id == set(ID_ROUTES) | GLOBAL_ID_ROUTES


@pytest.mark.parametrize(("method", "path"), list(ID_ROUTES))
def test_foreign_ids_are_not_found(
    method: str, path: str, org_a: Org, org_b: Org, client_for: ClientFor
) -> None:
    match = re.search(r"{(\w+)}", path)
    assert match is not None
    body = ID_ROUTES[(method, path)]
    before = _snapshot(org_a)

    def call(id_: object) -> Any:
        url = API + path.replace(match[0], str(id_))
        return client_for(org_b).request(method, url, json=body, follow_redirects=False)

    foreign, missing = call(org_a.ids[match[1]]), call(uuid4())

    assert foreign.status_code == 404, foreign.text
    assert org_a.marker not in foreign.text
    # Indistinguishable from an ID that never existed, apart from the request ID.
    a, b = foreign.json()["error"], missing.json()["error"]
    assert (a["code"], a["message"]) == (b["code"], b["message"])
    assert _snapshot(org_a) == before


# ---------- Lists, exports and summaries ----------


@pytest.mark.parametrize("path", READ_ROUTES)
def test_reads_never_contain_another_orgs_data(
    path: str, org_a: Org, org_b: Org, client_for: ClientFor
) -> None:
    r = client_for(org_b).get(API + path)
    assert r.status_code == 200, r.text
    secrets = [org_a.marker, str(org_a.id), str(org_a.user_id), *map(str, org_a.ids.values())]
    assert [s for s in secrets if s in r.text] == []


def test_every_read_route_is_covered() -> None:
    reads = {p for m, p in _operations() if m == "GET" and "{" not in p}
    skipped = {"/templates", "/items/import/sample"}  # shared content, no tenant data
    expected = {p for p in reads - skipped if not p.startswith(PUBLIC_PREFIXES)}
    assert {p.split("?")[0] for p in READ_ROUTES} == expected


def test_reads_do_return_own_data(org_b: Org, client_for: ClientFor) -> None:
    """Guards the test above: empty responses would pass it for the wrong reason."""
    c = client_for(org_b)
    for path in ("/items", "/items/export", "/notifications", "/locations", "/org/invites"):
        assert org_b.marker in c.get(API + path).text, path
    assert c.get(f"{API}/audit").json()["meta"]["total"] >= 1
    assert c.get(f"{API}/items/{org_b.ids['item_id']}/documents").json()


def test_filters_cannot_reach_another_org(org_a: Org, org_b: Org, client_for: ClientFor) -> None:
    c = client_for(org_b)
    for query in (
        {"location_id": org_a.ids["location_id"]},
        {"category_id": org_a.ids["category_id"]},
        {"responsible_user_id": org_a.user_id},
        {"q": org_a.marker},
    ):
        r = c.get(f"{API}/items", params={k: str(v) for k, v in query.items()})
        assert r.json()["data"] == [], query
    r = c.get(f"{API}/dashboard/summary", params={"location_id": str(org_a.ids["location_id"])})
    assert r.status_code == 404


def test_read_all_leaves_other_orgs_notifications_unread(
    org_a: Org, org_b: Org, client_for: ClientFor
) -> None:
    before = _snapshot(org_a)["notifications"]
    assert client_for(org_b).post(f"{API}/notifications/read-all").status_code == 200
    assert _snapshot(org_a)["notifications"] == before


# ---------- Foreign IDs inside request bodies ----------


def test_foreign_ids_in_bodies_are_rejected(org_a: Org, org_b: Org, client_for: ClientFor) -> None:
    a, b = org_a.ids, org_b.ids
    item = {
        "title": "New item",
        "category_id": b["category_id"],
        "location_id": b["location_id"],
        "responsible_user_id": org_b.user_id,
        "expiry_date": "2027-05-01",
    }
    own_item = f"/items/{b['item_id']}"
    own_loc = f"/locations/{b['location_id']}"
    cases: list[tuple[str, str, dict[str, Any]]] = [
        ("POST", "/items", {**item, "category_id": a["category_id"]}),
        ("POST", "/items", {**item, "location_id": a["location_id"]}),
        ("POST", "/items", {**item, "responsible_user_id": org_a.user_id}),
        ("PATCH", own_item, {"category_id": a["category_id"]}),
        ("PATCH", own_item, {"responsible_user_id": org_a.user_id}),
        ("PATCH", own_loc, {"manager_membership_id": a["member_id"]}),
        ("PATCH", f"/org/members/{b['member_id']}", {"location_ids": [a["location_id"]]}),
        (
            "POST",
            "/org/invites",
            {"email": "x@example.com", "role": "staff", "location_ids": [a["location_id"]]},
        ),
    ]
    c = client_for(org_b)
    wrong = {}
    for method, path, body in cases:
        payload = {
            k: [str(x) for x in v] if isinstance(v, list) else str(v) for k, v in body.items()
        }
        r = c.request(method, API + path, json=payload)
        if r.status_code != 404:
            wrong[f"{method} {path} {sorted(set(body) - set(item) or body)}"] = r.status_code
    assert wrong == {}


# ---------- Authentication ----------


def test_every_private_route_needs_a_token() -> None:
    c = TestClient(app, raise_server_exceptions=False)
    wrong = {}
    for method, path in _operations():
        if path.startswith(PUBLIC_PREFIXES):
            continue
        r = c.request(method, API + re.sub(r"{\w+}", str(uuid4()), path))
        if r.status_code != 401:
            wrong[f"{method} {path}"] = r.status_code
    assert wrong == {}


def test_token_cannot_mix_organizations(org_a: Org, org_b: Org) -> None:
    """A correctly signed token that names Org A but Org B's membership is refused."""
    token = create_access_token(
        user_id=org_b.user_id, org_id=org_a.id, membership_id=org_b.membership_id, role="owner"
    )
    r = TestClient(app).get(f"{API}/items", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


# ---------- Row-Level Security: holds even if a query forgets its tenant filter ----------


@pytest.mark.parametrize("table", TENANT_TABLES)
def test_rls_hides_other_orgs_rows(table: str, org_a: Org, org_b: Org) -> None:
    count = text(f"SELECT count(*) FROM {table} WHERE organization_id = :o")
    # With no tenant bound the policy fails closed: no rows on a new connection, and an error on a
    # pooled one, where the setting is left as '' after an earlier transaction.
    with SessionLocal() as s:
        try:
            unbound = s.scalar(count, {"o": org_a.id})
        except DataError:
            unbound = 0
    assert unbound == 0, "visible with no tenant bound"
    with SessionLocal() as s, s.begin():
        bind_tenant(s, org_b.id)
        assert s.scalar(count, {"o": org_a.id}) == 0, "visible to another tenant"
        assert (s.scalar(count, {"o": org_b.id}) or 0) > 0, "own rows must be visible"


def test_rls_blocks_writes_into_another_org(org_a: Org, org_b: Org) -> None:
    with SessionLocal() as s:
        bind_tenant(s, org_b.id)
        with pytest.raises(DBAPIError, match="row-level security"):
            s.execute(
                text(
                    "INSERT INTO locations (id, organization_id, name, timezone) "
                    "VALUES (gen_random_uuid(), :o, 'Planted', 'UTC')"
                ),
                {"o": org_a.id},
            )
