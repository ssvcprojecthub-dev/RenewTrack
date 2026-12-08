from fastapi.testclient import TestClient

from app.main import app


def test_health_ok() -> None:
    r = TestClient(app).get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "X-Request-ID" in r.headers


def test_unauthenticated_items_returns_error_envelope() -> None:
    r = TestClient(app).get("/api/v1/items")
    assert r.status_code == 401
    body = r.json()["error"]
    assert body["code"] == "AUTH_REQUIRED"
    assert body["request_id"]


def test_openapi_contract_is_served() -> None:
    r = TestClient(app).get("/api/v1/openapi.json")
    assert r.status_code == 200
    assert "/api/v1/items/{item_id}/renew" in r.json()["paths"]
