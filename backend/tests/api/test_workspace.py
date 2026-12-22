"""End-to-end API tests across all workspace routers with real Postgres + RLS."""

from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


def _register_owner(client: TestClient) -> tuple[dict[str, str], str]:
    email = f"ws-{uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Workspace Test Org",
            "name": "Owner User",
            "email": email,
            "password": "Str0ng-Password!",
            "timezone": "Asia/Kolkata",
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, r.json()["user"]["id"]


@pytest.mark.db
def test_full_workspace_lifecycle() -> None:
    client = TestClient(app)
    headers, user_id = _register_owner(client)

    # /org/me and /org
    me = client.get("/api/v1/org/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "owner"

    # Locations CRUD
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"name": "Main Clinic", "address": "123 High St", "timezone": "Asia/Kolkata"},
    )
    assert loc.status_code == 201, loc.text
    loc_id = loc.json()["id"]
    assert len(client.get("/api/v1/locations", headers=headers).json()) == 1

    # Categories
    cat = client.post("/api/v1/items/categories", headers=headers, json={"name": "Safety"})
    assert cat.status_code == 201
    cat_id = cat.json()["id"]

    # Items create, detail, patch, renew, history, archive, unarchive
    expiry = (date.today() + timedelta(days=5)).isoformat()
    created = client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": "Fire Safety Certificate",
            "category_id": cat_id,
            "location_id": loc_id,
            "responsible_user_id": user_id,
            "expiry_date": expiry,
            "cycle_type": "yearly",
        },
    )
    assert created.status_code == 201, created.text
    item_id = created.json()["id"]

    detail = client.get(f"/api/v1/items/{item_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["title"] == "Fire Safety Certificate"

    patched = client.patch(
        f"/api/v1/items/{item_id}",
        headers=headers,
        json={"title": "Updated Fire Cert", "notes": "Checked"},
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Updated Fire Cert"

    new_expiry = (date.today() + timedelta(days=365)).isoformat()
    renewed = client.post(
        f"/api/v1/items/{item_id}/renew",
        headers=headers,
        json={"new_expiry_date": new_expiry},
    )
    assert renewed.status_code == 200
    assert len(client.get(f"/api/v1/items/{item_id}/history", headers=headers).json()) == 2

    assert client.post(f"/api/v1/items/{item_id}/archive", headers=headers).json()["archived"]
    assert not client.post(f"/api/v1/items/{item_id}/unarchive", headers=headers).json()["archived"]

    # Dashboard summary & Calendar
    summary = client.get("/api/v1/dashboard/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total"] == 1

    month = new_expiry[:7]
    cal = client.get(f"/api/v1/calendar?month={month}", headers=headers)
    assert cal.status_code == 200
    assert any(d["date"] == new_expiry for d in cal.json()["days"])

    # Notifications, settings, audit, CSV export
    assert client.get("/api/v1/notifications", headers=headers).status_code == 200
    assert client.post("/api/v1/notifications/read-all", headers=headers).status_code == 200

    rem = client.patch(
        "/api/v1/settings/reminders",
        headers=headers,
        json={"offsets_days": [60, 30, 7], "overdue_repeat_days": 2},
    )
    assert rem.status_code == 200
    assert rem.json()["offsets_days"] == [60, 30, 7]

    audit_resp = client.get("/api/v1/audit", headers=headers)
    assert audit_resp.status_code == 200
    assert audit_resp.json()["meta"]["total"] >= 3

    sample = client.get("/api/v1/items/import/sample", headers=headers)
    assert sample.status_code == 200
    assert "title,category,location" in sample.text

    exp = client.get("/api/v1/items/export", headers=headers)
    assert exp.status_code == 200
    assert "Updated Fire Cert" in exp.text

    # CSV import (1 valid row + 1 invalid row)
    csv_data = (
        b"title,category,location,expiry_date,cycle_type\n"
        b"Imported Permit,Safety,Main Clinic,2027-06-30,yearly\n"
        b"X,Safety,Main Clinic,bad-date,none\n"
    )
    imp = client.post(
        "/api/v1/items/import",
        headers=headers,
        files={"file": ("test.csv", csv_data, "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["rows_imported"] == 1
    assert imp.json()["rows_failed"] == 1

    # Org update & members list & location update
    org_upd = client.patch(
        "/api/v1/org",
        headers=headers,
        json={"name": "Updated Workspace Org"},
    )
    assert org_upd.status_code == 200
    assert org_upd.json()["name"] == "Updated Workspace Org"
    assert len(client.get("/api/v1/org/members", headers=headers).json()) == 1

    loc_upd = client.patch(
        f"/api/v1/locations/{loc_id}",
        headers=headers,
        json={"name": "Main Clinic HQ", "timezone": "Asia/Calcutta"},
    )
    assert loc_upd.status_code == 200
    assert loc_upd.json()["timezone"] == "Asia/Kolkata"

    # Invites create / list / revoke
    inv = client.post(
        "/api/v1/org/invites",
        headers=headers,
        json={"email": f"inv-{uuid4().hex[:8]}@example.com", "role": "staff"},
    )
    assert inv.status_code == 201, inv.text
    inv_id = inv.json()["id"]
    assert len(client.get("/api/v1/org/invites", headers=headers).json()) >= 1
    assert client.delete(f"/api/v1/org/invites/{inv_id}", headers=headers).status_code == 204

    # Reminder planner worker & detect_stuck run cleanly against live DB
    from app.workers.tasks.reminders import detect_stuck, plan_reminders

    assert plan_reminders() >= 0
    assert detect_stuck() >= 0

    # Password reset request + confirm end-to-end
    reset_email = f"rst-{uuid4().hex[:10]}@example.com"
    r_reg = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Reset Org",
            "name": "Resetter",
            "email": reset_email,
            "password": "Str0ng-Password!",
        },
    )
    assert r_reg.status_code == 201
    assert (
        client.post("/api/v1/auth/password-reset/request", json={"email": reset_email}).status_code
        == 204
    )
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": "invalid-token", "new_password": "NewStr0ng-Password!"},
        ).status_code
        == 400
    )

    # Storage sniff & key helpers + local storage round-trip
    from uuid import UUID

    from app.integrations.storage import LocalStorage, build_storage_key, sniff_content_type

    assert sniff_content_type(b"%PDF-1.7 hello") == "application/pdf"
    assert sniff_content_type(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert sniff_content_type(b"\xff\xd8\xff\xe0") == "image/jpeg"
    assert sniff_content_type(b"MZexecutable") is None
    key = build_storage_key(UUID(loc.json()["id"]), UUID(item_id))
    ls = LocalStorage("/tmp/rt-test-storage")
    ls.write(key, b"%PDF-1.4 test")
    assert ls.read_head(key, 5) == b"%PDF-"
    assert ls.size(key) > 0
    ls.delete(key)

    # Templates list endpoint
    tpls = client.get("/api/v1/templates", headers=headers)
    assert tpls.status_code == 200
    if tpls.json():
        tpl_id = tpls.json()[0]["id"]
        assert client.get(f"/api/v1/templates/{tpl_id}", headers=headers).status_code == 200
