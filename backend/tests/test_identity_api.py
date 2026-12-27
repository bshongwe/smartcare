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



def test_mobile_login_returns_bearer_token_without_cookies(monkeypatch):
    user_id = uuid4()
    monkeypatch.setattr(
        identity_router,
        "consume_login_rate_limit",
        lambda **kwargs: False,
    )
    monkeypatch.setattr(
        identity_router,
        "authenticate_user",
        lambda **kwargs: {
            "id": user_id,
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    monkeypatch.setattr(
        identity_router,
        "create_session",
        lambda **kwargs: {
            "token": "mobile-session-token",
            "csrf_token": None,
            "lifetime": 2_592_000,
            "expires_at": "2027-01-01T00:00:00Z",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "person@example.com",
            "password": "A sufficiently long password 2026",
            "client_type": "mobile",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "mobile-session-token"
    assert response.json()["token_type"] == "Bearer"
    assert "smartcare_session" not in response.cookies


def test_web_login_sets_http_only_session_and_csrf_cookies(monkeypatch):
    user_id = uuid4()
    monkeypatch.setattr(
        identity_router,
        "consume_login_rate_limit",
        lambda **kwargs: False,
    )
    monkeypatch.setattr(
        identity_router,
        "authenticate_user",
        lambda **kwargs: {
            "id": user_id,
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    monkeypatch.setattr(
        identity_router,
        "create_session",
        lambda **kwargs: {
            "token": "web-session-token",
            "csrf_token": "csrf-token",
            "lifetime": 43_200,
            "expires_at": "2026-12-28T00:00:00Z",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "person@example.com",
            "password": "A sufficiently long password 2026",
            "client_type": "web",
        },
    )

    assert response.status_code == 200
    assert "access_token" not in response.json()
    assert response.cookies["smartcare_session"] == "web-session-token"
    assert response.cookies["smartcare_csrf"] == "csrf-token"
    assert "httponly" in response.headers["set-cookie"].lower()


def test_web_logout_requires_matching_csrf_and_revokes_session(monkeypatch):
    monkeypatch.setattr(
        "backend.app.identity.dependencies.get_session_user",
        lambda token: {
            "session_id": uuid4(),
            "user_id": uuid4(),
            "client_type": "web",
            "csrf_token_hash": b"expected-digest",
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    monkeypatch.setattr(
        "backend.app.identity.dependencies.token_digest_matches",
        lambda token, digest: token == "csrf-token" and digest == b"expected-digest",
    )
    revoked = []
    monkeypatch.setattr(
        identity_router,
        "revoke_session",
        lambda session_id: revoked.append(session_id),
    )
    client.cookies.set("smartcare_session", "web-session-token")
    client.cookies.set("smartcare_csrf", "csrf-token")

    try:
        response = client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": "csrf-token"},
        )
    finally:
        client.cookies.clear()

    assert response.status_code == 204
    assert len(revoked) == 1


def test_login_is_throttled_before_password_authentication(monkeypatch):
    authenticated = []
    monkeypatch.setattr(
        identity_router,
        "consume_login_rate_limit",
        lambda **kwargs: True,
    )
    monkeypatch.setattr(
        identity_router,
        "authenticate_user",
        lambda **kwargs: authenticated.append(True),
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "person@example.com",
            "password": "A sufficiently long password 2026",
            "client_type": "mobile",
        },
    )

    assert response.status_code == 429
    assert response.headers["retry-after"] == "900"
    assert authenticated == []


def test_web_logout_rejects_missing_csrf_header(monkeypatch):
    monkeypatch.setattr(
        "backend.app.identity.dependencies.get_session_user",
        lambda token: {
            "session_id": uuid4(),
            "user_id": uuid4(),
            "client_type": "web",
            "csrf_token_hash": b"expected-digest",
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    client.cookies.set("smartcare_session", "web-session-token")
    client.cookies.set("smartcare_csrf", "csrf-token")
    try:
        response = client.post("/api/v1/auth/logout")
    finally:
        client.cookies.clear()

    assert response.status_code == 403


def test_web_session_cannot_be_used_as_bearer_token(monkeypatch):
    monkeypatch.setattr(
        "backend.app.identity.dependencies.get_session_user",
        lambda token: {
            "session_id": uuid4(),
            "user_id": uuid4(),
            "client_type": "web",
            "csrf_token_hash": b"expected-digest",
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer web-session-token"},
    )

    assert response.status_code == 401


def test_mobile_session_cannot_be_used_as_web_cookie(monkeypatch):
    monkeypatch.setattr(
        "backend.app.identity.dependencies.get_session_user",
        lambda token: {
            "session_id": uuid4(),
            "user_id": uuid4(),
            "client_type": "mobile",
            "csrf_token_hash": None,
            "email": "person@example.com",
            "display_name": "Demo Person",
        },
    )
    client.cookies.set("smartcare_session", "mobile-session-token")
    try:
        response = client.get("/api/v1/users/me")
    finally:
        client.cookies.clear()

    assert response.status_code == 401
