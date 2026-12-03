from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "Ruru Assistant"
    assert payload["health"] == "/api/v1/health"


def test_health_endpoint_ok(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.health.check_database_connection",
        lambda: (True, None),
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["dependencies"]["database"]["status"] == "up"
    assert payload["dependencies"]["redis"]["status"] == "configured"


def test_health_endpoint_degraded(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.health.check_database_connection",
        lambda: (False, "OperationalError"),
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["dependencies"]["database"]["status"] == "down"


def test_structured_404_error_response() -> None:
    response = client.get("/api/v1/nonexistent")
    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "http_404"
    assert payload["error"]["message"] == "Not Found"
    assert payload["error"]["request_id"]

