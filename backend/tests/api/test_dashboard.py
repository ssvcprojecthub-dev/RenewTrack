"""API tests for dashboard summary and threshold endpoints (RT-257)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.api.deps import get_context
from app.domain.permissions import Actor, Role
from app.main import app
from app.services.context import RequestContext

ORG_ID = uuid4()
USER_ID = uuid4()
MEM_ID = uuid4()
LOC_MAIN = uuid4()
LOC_OTHER = uuid4()


def _mock_ctx(role: Role, *, location_ids: frozenset[UUID] | None = None) -> RequestContext:
    session = MagicMock()
    org = SimpleNamespace(
        id=ORG_ID,
        default_timezone="UTC",
        status_thresholds={"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
    )
    loc = SimpleNamespace(id=LOC_MAIN, organization_id=ORG_ID, name="Main Clinic", timezone="UTC")

    def _get(model: type[object], pk: UUID) -> object | None:
        if pk == ORG_ID:
            return org
        return None

    session.get.side_effect = _get
    session.scalars.return_value.one_or_none.return_value = loc
    session.scalars.return_value.all.side_effect = [
        [loc],
        [
            SimpleNamespace(
                id=uuid4(),
                organization_id=ORG_ID,
                location_id=LOC_MAIN,
                current_expiry_date=date(2099, 1, 1),
                archived_at=None,
            )
        ],
    ]
    return RequestContext(
        session=session,
        organization_id=ORG_ID,
        membership_id=MEM_ID,
        actor=Actor(
            user_id=USER_ID,
            role=role,
            location_ids=location_ids if location_ids is not None else frozenset({LOC_MAIN}),
        ),
        ip="127.0.0.1",
    )


def test_dashboard_summary_requires_authentication() -> None:
    r = TestClient(app).get("/api/v1/dashboard/summary")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "AUTH_REQUIRED"


def test_dashboard_openapi_contract() -> None:
    paths = TestClient(app).get("/api/v1/openapi.json").json()["paths"]
    assert "/api/v1/dashboard/summary" in paths
    assert "/api/v1/dashboard/thresholds" in paths


def test_dashboard_summary_positive_and_location_filter() -> None:
    ctx = _mock_ctx(Role.VIEWER)
    app.dependency_overrides[get_context] = lambda: ctx
    try:
        r = TestClient(app).get("/api/v1/dashboard/summary")
        assert r.status_code == 200
        body = r.json()
        assert body["totals"]["healthy"] == 1
        assert body["total_active"] == 1
        assert body["thresholds"] == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}
        assert len(body["locations"]) == 1
        assert body["locations"][0]["location_name"] == "Main Clinic"
    finally:
        app.dependency_overrides.clear()


def test_dashboard_summary_invalid_uuid_and_hidden_location() -> None:
    ctx = _mock_ctx(Role.MANAGER, location_ids=frozenset({LOC_MAIN}))
    app.dependency_overrides[get_context] = lambda: ctx
    try:
        bad = TestClient(app).get("/api/v1/dashboard/summary?location_id=not-a-uuid")
        assert bad.status_code == 422

        # Location not in manager's scope returns 404 (never 403/200)
        hidden = TestClient(app).get(f"/api/v1/dashboard/summary?location_id={LOC_OTHER}")
        assert hidden.status_code == 404
        assert hidden.json()["error"]["code"] == "NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_update_thresholds_authorization_and_validation() -> None:
    # Non-owner gets 403 PERMISSION_DENIED
    admin_ctx = _mock_ctx(Role.ADMIN)
    app.dependency_overrides[get_context] = lambda: admin_ctx
    try:
        denied = TestClient(app).patch(
            "/api/v1/dashboard/thresholds",
            json={"expiring_7": 10, "expiring_30": 30, "expiring_90": 90},
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
    finally:
        app.dependency_overrides.clear()

    # Owner succeeds with valid ordering and gets 422 on invalid ordering
    owner_ctx = _mock_ctx(Role.OWNER)
    app.dependency_overrides[get_context] = lambda: owner_ctx
    try:
        ok = TestClient(app).patch(
            "/api/v1/dashboard/thresholds",
            json={"expiring_7": 14, "expiring_30": 45, "expiring_90": 120},
        )
        assert ok.status_code == 200
        assert ok.json() == {"expiring_7": 14, "expiring_30": 45, "expiring_90": 120}

        invalid = TestClient(app).patch(
            "/api/v1/dashboard/thresholds",
            json={"expiring_7": 30, "expiring_30": 30, "expiring_90": 90},
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    finally:
        app.dependency_overrides.clear()


def test_dashboard_summary_uses_utc_fallback_when_location_tz_missing() -> None:
    # Ensure schema serialization accepts zeroed counts cleanly
    session = MagicMock()
    org = SimpleNamespace(
        id=ORG_ID,
        default_timezone="UTC",
        status_thresholds={"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
    )
    session.get.return_value = org
    session.scalars.return_value.all.side_effect = [
        [SimpleNamespace(id=LOC_MAIN, organization_id=ORG_ID, name="Empty", timezone="")],
        [],
    ]
    ctx = RequestContext(
        session=session,
        organization_id=ORG_ID,
        membership_id=MEM_ID,
        actor=Actor(user_id=USER_ID, role=Role.OWNER, location_ids=frozenset()),
        ip=None,
    )
    app.dependency_overrides[get_context] = lambda: ctx
    try:
        r = TestClient(app).get("/api/v1/dashboard/summary")
        assert r.status_code == 200
        assert r.json()["total_active"] == 0
        assert r.json()["locations"][0]["timezone"] == "UTC"
        assert datetime.now(UTC).year >= 2026
    finally:
        app.dependency_overrides.clear()
