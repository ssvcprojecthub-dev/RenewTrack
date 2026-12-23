"""Shared by API tests that need a signed-in owner, not the sign-up flow itself."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.db.session import SystemSessionLocal
from app.models import User


def register_and_login(client: TestClient, **body: str) -> Response:
    """Register, confirm the email address directly in the database, then sign in."""
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    with SystemSessionLocal() as s, s.begin():
        user = s.scalars(select(User).where(User.email == body["email"])).one()
        user.status, user.email_verified_at = "active", datetime.now(UTC)
    r = client.post(
        "/api/v1/auth/login", json={"email": body["email"], "password": body["password"]}
    )
    assert r.status_code == 200, r.text
    return r
