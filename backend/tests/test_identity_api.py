from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.identity import router as identity_router
from backend.app.identity.email_delivery import get_email_delivery
from backend.app.main import app

client = TestClient(app)


class FakeDelivery:
    def __init__(self):
        self.sent = []

    def send_verification(self, *, email, display_name, token):
        self.sent.append((email, display_name, token))


def test_registration_returns_generic_response_and_sends_verification(
    monkeypatch,
):
    delivery = FakeDelivery()
    monkeypatch.setattr(
        identity_router,
        "register_user",
        lambda **kwargs: "one-time-verification-token",
    )
    app.dependency_overrides[get_email_delivery] = lambda: delivery
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Person@Example.com",
                "password": "A sufficiently long password 2026",
                "display_name": "  Demo   Person ",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 202
    assert "verification instructions" in response.json()["message"]
    assert delivery.sent == [
        (
            "person@example.com",
            "Demo Person",
            "one-time-verification-token",
        )
    ]
    assert "one-time-verification-token" not in response.text


def test_registration_does_not_reveal_existing_account(monkeypatch):
    monkeypatch.setattr(identity_router, "register_user", lambda **kwargs: None)
    app.dependency_overrides[get_email_delivery] = lambda: FakeDelivery()
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "person@example.com",
                "password": "A sufficiently long password 2026",
                "display_name": "Demo Person",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 202
    assert "verification instructions" in response.json()["message"]


def test_email_verification_rejects_invalid_token(monkeypatch):
    monkeypatch.setattr(identity_router, "verify_email_token", lambda token: False)
    response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": "this-is-an-invalid-verification-token"},
    )
    assert response.status_code == 400


def test_users_me_requires_authentication():
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401


def test_users_me_returns_authenticated_session_user(monkeypatch):
    user_id = uuid4()
    monkeypatch.setattr(
        "backend.app.identity.dependencies.get_session_user",
        lambda token: {
            "session_id": uuid4(),
            "user_id": user_id,
            "client_type": "mobile",
            "csrf_token_hash": None,
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer valid-mobile-token"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "id": str(user_id),
        "email": "person@example.com",
        "display_name": "Demo Person",
    }
