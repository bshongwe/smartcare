from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def test_liveness_does_not_require_database() -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_returns_503_when_database_is_unavailable(
    monkeypatch,
) -> None:
    monkeypatch.setattr("backend.app.main.check_database", lambda: False)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready."


def test_readiness_returns_ready_when_database_is_available(
    monkeypatch,
) -> None:
    monkeypatch.setattr("backend.app.main.check_database", lambda: True)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
