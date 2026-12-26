"""API and database tests for GET/PATCH /org organization settings (RT-325)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.api.deps import get_context
from app.db.session import SessionLocal, SystemSessionLocal
from app.domain.permissions import Actor, Role
from app.main import app
from app.models import AuditLog
from app.services.context import RequestContext
from tests.api.test_access_rules import A, _no_throttle, client, member, owner  # noqa: F401

pytestmark = pytest.mark.db


def _org_audit_entries(org_id: str) -> list[AuditLog]:
    with SystemSessionLocal() as s:
        return list(
            s.scalars(
                select(AuditLog)
                .where(
                    AuditLog.organization_id == UUID(org_id),
                    AuditLog.action == "org.updated",
                )
                .order_by(AuditLog.id.asc())
            ).all()
        )


def test_get_org_settings_for_authenticated_members() -> None:
    owner_headers, user = owner()
    org_id = user["organization_id"]

    r = client().get(f"{A}/org", headers=owner_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == org_id
    assert body["name"] == "Org X"
    assert body["plan"] == "pro"
    assert body["default_timezone"] == "UTC"
    assert body["status_thresholds"] == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}
    assert body["created_at"]

    viewer_headers, _ = member(org_id, "viewer")
    vr = client().get(f"{A}/org", headers=viewer_headers)
    assert vr.status_code == 200
    assert vr.json()["id"] == org_id


def test_get_and_patch_org_require_authentication() -> None:
    assert client().get(f"{A}/org").status_code == 401
    assert client().get(f"{A}/org").json()["error"]["code"] == "AUTH_REQUIRED"

    patch = client().patch(f"{A}/org", json={"name": "Anon Org"})
    assert patch.status_code == 401
    assert patch.json()["error"]["code"] == "AUTH_REQUIRED"


@pytest.mark.parametrize("role", ["admin", "manager", "staff", "viewer"])
def test_patch_org_forbids_non_owner_roles_and_writes_no_audit(role: str) -> None:
    owner_headers, user = owner()
    org_id = user["organization_id"]
    headers, _ = member(org_id, role)

    r = client().patch(f"{A}/org", headers=headers, json={"name": "Hijacked Name"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_DENIED"

    assert client().get(f"{A}/org", headers=owner_headers).json()["name"] == "Org X"
    assert _org_audit_entries(org_id) == []


def test_patch_org_updates_database_supports_partial_updates_and_audits() -> None:
    headers, user = owner()
    org_id = user["organization_id"]

    # Partial update: name only
    r1 = client().patch(f"{A}/org", headers=headers, json={"name": "  Northwind Care  "})
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["name"] == "Northwind Care"
    assert b1["default_timezone"] == "UTC"
    assert b1["status_thresholds"] == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}

    # Partial update: timezone alias normalization + partial thresholds merge
    r2 = client().patch(
        f"{A}/org",
        headers=headers,
        json={
            "default_timezone": "Asia/Calcutta",
            "status_thresholds": {"expiring_7": 10},
        },
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["name"] == "Northwind Care"
    assert b2["default_timezone"] == "Asia/Kolkata"
    assert b2["status_thresholds"] == {"expiring_7": 10, "expiring_30": 30, "expiring_90": 90}

    # Persisted in PostgreSQL across a fresh GET
    fetched = client().get(f"{A}/org", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json() == b2

    entries = _org_audit_entries(org_id)
    assert len(entries) == 2
    assert entries[0].actor_user_id == UUID(user["id"])
    assert entries[0].entity_type == "organization"
    assert entries[0].entity_id == UUID(org_id)
    assert entries[0].changes == {"name": {"from": "Org X", "to": "Northwind Care"}}
    assert entries[1].changes == {
        "default_timezone": {"from": "UTC", "to": "Asia/Kolkata"},
        "status_thresholds": {
            "from": {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
            "to": {"expiring_7": 10, "expiring_30": 30, "expiring_90": 90},
        },
    }

    audit_feed = client().get(f"{A}/audit", headers=headers, params={"area": "settings"})
    assert audit_feed.status_code == 200
    org_events = [e for e in audit_feed.json()["data"] if e["action"] == "org.updated"]
    assert len(org_events) == 2
    assert org_events[0]["entity_name"] == "Northwind Care"


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"name": "   "},
        {"name": "X"},
        {"default_timezone": "Not/A_Real_Zone"},
        {"status_thresholds": {"expiring_7": 30}},
        {"status_thresholds": {"expiring_90": 2000}},
        {"status_thresholds": {"expiring_7": True}},
        {"status_thresholds": {"extra_bucket": 5}},
        {"plan": "enterprise"},
        {"id": "00000000-0000-0000-0000-000000000001"},
    ],
)
def test_patch_org_rejects_invalid_and_protected_fields_without_audit(bad_payload: dict) -> None:
    headers, user = owner()
    org_id = user["organization_id"]

    r = client().patch(f"{A}/org", headers=headers, json=bad_payload)
    assert r.status_code == 422, r.text

    current = client().get(f"{A}/org", headers=headers).json()
    assert current["name"] == "Org X"
    assert current["plan"] == "pro"
    assert current["default_timezone"] == "UTC"
    assert current["status_thresholds"] == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}
    assert _org_audit_entries(org_id) == []


def test_cross_organization_settings_isolation() -> None:
    headers_a, user_a = owner()
    headers_b, user_b = owner()

    patch_b = client().patch(
        f"{A}/org",
        headers=headers_b,
        json={"name": "Org B Updated", "default_timezone": "Europe/London"},
    )
    assert patch_b.status_code == 200
    assert patch_b.json()["id"] == user_b["organization_id"]

    # Org A remains completely untouched and sees none of Org B's changes or audits.
    get_a = client().get(f"{A}/org", headers=headers_a)
    assert get_a.status_code == 200
    assert get_a.json()["id"] == user_a["organization_id"]
    assert get_a.json()["name"] == "Org X"
    assert get_a.json()["default_timezone"] == "UTC"
    assert _org_audit_entries(user_a["organization_id"]) == []


def test_missing_organization_returns_404() -> None:
    missing_org_id = uuid4()

    def _missing_org_ctx():
        with SessionLocal() as session:
            yield RequestContext(
                session=session,
                organization_id=missing_org_id,
                membership_id=uuid4(),
                actor=Actor(user_id=uuid4(), role=Role.OWNER, location_ids=frozenset()),
                ip="127.0.0.1",
            )

    app.dependency_overrides[get_context] = _missing_org_ctx
    try:
        get_resp = client().get(f"{A}/org")
        assert get_resp.status_code == 404
        assert get_resp.json()["error"]["code"] == "NOT_FOUND"

        patch_resp = client().patch(f"{A}/org", json={"name": "Missing Org"})
        assert patch_resp.status_code == 404
        assert patch_resp.json()["error"]["code"] == "NOT_FOUND"
        assert _org_audit_entries(str(missing_org_id)) == []
    finally:
        app.dependency_overrides.clear()
