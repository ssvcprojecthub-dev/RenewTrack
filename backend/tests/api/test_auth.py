"""API tests for register, login, lockout, refresh rotation, logout and password reset."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


def _unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid4().hex[:10]}@example.com"


@pytest.mark.db
def test_register_login_refresh_and_logout_flow() -> None:
    client = TestClient(app)
    email = _unique_email("owner")
    password = "Str0ng-Password!"

    # Register organization + owner
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Acme Clinic",
            "name": "Asha Rao",
            "email": email,
            "password": password,
            "timezone": "Asia/Kolkata",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["token_type"] == "bearer"
    assert reg_body["role"] == "owner"
    assert reg_body["user"]["email"] == email
    assert "rt_refresh" in reg.cookies

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Other Org",
            "name": "Other",
            "email": email,
            "password": password,
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "CONFLICT_DUPLICATE_EMAIL"

    # Access token works on protected endpoint
    items = client.get(
        "/api/v1/items",
        headers={"Authorization": f"Bearer {reg_body['access_token']}"},
    )
    assert items.status_code == 200
    assert items.json()["meta"]["total"] == 0

    # Login with valid credentials
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    assert login.json()["role"] == "owner"
    old_refresh = login.cookies["rt_refresh"]

    # Refresh rotates cookie
    ref = client.post("/api/v1/auth/refresh", cookies={"rt_refresh": old_refresh})
    assert ref.status_code == 200, ref.text
    new_refresh = ref.cookies["rt_refresh"]
    assert new_refresh != old_refresh

    # Reusing rotated token revokes family
    reused = client.post("/api/v1/auth/refresh", cookies={"rt_refresh": old_refresh})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "AUTH_TOKEN_EXPIRED"

    after_reuse = client.post("/api/v1/auth/refresh", cookies={"rt_refresh": new_refresh})
    assert after_reuse.status_code == 401

    # Login again and logout
    login2 = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login2.status_code == 200
    rt2 = login2.cookies["rt_refresh"]
    out = client.post("/api/v1/auth/logout", cookies={"rt_refresh": rt2})
    assert out.status_code == 204
    assert client.post("/api/v1/auth/refresh", cookies={"rt_refresh": rt2}).status_code == 401


@pytest.mark.db
def test_login_lockout_after_five_failures() -> None:
    client = TestClient(app)
    email = _unique_email("lockout")
    password = "Str0ng-Password!"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Lockout Test Org",
            "name": "Tester",
            "email": email,
            "password": password,
        },
    )
    assert reg.status_code == 201

    for attempt in range(4):
        bad = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
        assert bad.status_code == 401, f"attempt {attempt + 1}: {bad.text}"
        assert bad.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"

    locked = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
    assert locked.status_code == 423
    assert locked.json()["error"]["code"] == "AUTH_ACCOUNT_LOCKED"

    # Even the correct password is blocked while locked
    still_locked = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert still_locked.status_code == 423


@pytest.mark.db
def test_login_unknown_email_returns_generic_401() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/v1/auth/login",
        json={"email": _unique_email("missing"), "password": "SomePassword!1"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
