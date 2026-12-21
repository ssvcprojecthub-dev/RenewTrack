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
    assert summary.json()["total_active"] == 1
    assert summary.json()["locations"][0]["location_name"] == "Main Clinic"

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
