import hashlib
import hmac
from typing import Any
from uuid import UUID

from backend.app.core.config import get_settings
from backend.app.core.database import open_connection
from backend.app.identity.security import (
    generate_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)

LOGIN_WINDOW_SECONDS = 900
LOGIN_MAX_ATTEMPTS = 10
WEB_SESSION_SECONDS = 43_200
MOBILE_SESSION_SECONDS = 2_592_000


def register_user(*, email: str, password: str, display_name: str) -> str | None:
    """Create a pending patient account and return its raw verification token."""
    password_hash = hash_password(password)
    token = generate_token()
    with open_connection() as connection:
        row = connection.execute(
            """
            INSERT INTO identity.users (email, password_hash, display_name)
            VALUES (%s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id
            """,
            (email, password_hash, display_name),
        ).fetchone()
        if row is None:
            return None

        user_id = row[0]
        connection.execute(
            """
            INSERT INTO identity.user_roles (user_id, role_id)
            SELECT %s, id FROM identity.roles WHERE code = 'patient'
            ON CONFLICT (user_id, role_id) DO NOTHING
            """,
            (user_id,),
        )
        connection.execute(
            """
            INSERT INTO identity.one_time_tokens
                (user_id, purpose, token_hash, expires_at)
            VALUES (%s, 'email_verification', %s, now() + interval '24 hours')
            """,
            (user_id, hash_token(token)),
        )
    return token


def verify_email_token(token: str) -> bool:
    with open_connection() as connection:
        row = connection.execute(
            """
            UPDATE identity.one_time_tokens
            SET consumed_at = now()
            WHERE token_hash = %s
              AND purpose = 'email_verification'
              AND consumed_at IS NULL
              AND expires_at > now()
            RETURNING user_id
            """,
            (hash_token(token),),
        ).fetchone()
        if row is None:
            return False

        updated = connection.execute(
            """
            UPDATE identity.users
            SET status = 'active', email_verified_at = now(),
                updated_at = now()
            WHERE id = %s AND status = 'pending_verification'
            RETURNING id
            """,
            (row[0],),
        ).fetchone()
        return updated is not None


def consume_login_rate_limit(*, email: str, client_ip: str) -> bool:
    """Atomically consume email and IP buckets; return True when blocked."""
    settings = get_settings()
    configured = settings.auth_rate_limit_secret
    if configured is None:
        if settings.app_env not in {"development", "test"}:
            raise RuntimeError("AUTH_RATE_LIMIT_SECRET is required.")
        secret = b"smartcare-local-development-rate-limit-key"
    else:
        secret = configured.get_secret_value().encode("utf-8")
    if len(secret) < 32:
        raise RuntimeError("AUTH_RATE_LIMIT_SECRET must be at least 32 bytes.")

    values = (f"login:email:{email}", f"login:ip:{client_ip}")
    blocked = False
    with open_connection() as connection:
        for value in values:
            key = hmac.new(secret, value.encode(), hashlib.sha256).hexdigest()
            row = connection.execute(
                """
                INSERT INTO identity.auth_rate_limits
                    (bucket_key, window_started_at, attempt_count, updated_at)
                VALUES (%s, now(), 1, now())
                ON CONFLICT (bucket_key) DO UPDATE SET
                    window_started_at = CASE
                        WHEN identity.auth_rate_limits.window_started_at
                            <= now() - (%s * interval '1 second')
                        THEN now()
                        ELSE identity.auth_rate_limits.window_started_at
                    END,
                    attempt_count = CASE
                        WHEN identity.auth_rate_limits.window_started_at
                            <= now() - (%s * interval '1 second')
                        THEN 1
                        ELSE identity.auth_rate_limits.attempt_count + 1
                    END,
                    blocked_until = CASE
                        WHEN identity.auth_rate_limits.window_started_at
                            <= now() - (%s * interval '1 second')
                        THEN NULL
                        WHEN identity.auth_rate_limits.blocked_until > now()
                        THEN identity.auth_rate_limits.blocked_until
                        WHEN identity.auth_rate_limits.attempt_count + 1 >= %s
                        THEN now() + (%s * interval '1 second')
                        ELSE identity.auth_rate_limits.blocked_until
                    END,
                    updated_at = now()
                RETURNING blocked_until > now()
                """,
                (
                    key,
                    LOGIN_WINDOW_SECONDS,
                    LOGIN_WINDOW_SECONDS,
                    LOGIN_WINDOW_SECONDS,
                    LOGIN_MAX_ATTEMPTS + 1,
                    LOGIN_WINDOW_SECONDS,
                ),
            ).fetchone()
            blocked = blocked or bool(row and row[0])
    return blocked


def get_login_user(email: str) -> dict[str, Any] | None:
    with open_connection() as connection:
        row = connection.execute(
            """
            SELECT id, password_hash, display_name, status, email_verified_at
            FROM identity.users WHERE email = %s
            """,
            (email,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "password_hash": row[1],
        "display_name": row[2],
        "status": row[3],
        "email_verified_at": row[4],
    }


_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=2$u9KKmRVjUkeKHmaV07tbgg$"
    "CYmGx2kaItlA1Tsy5pTZSVYwjxy8QdhxkMWqnnWtbaw"
)


def authenticate_user(*, email: str, password: str) -> dict[str, Any] | None:
    user = get_login_user(email)
    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    if user["status"] != "active" or user["email_verified_at"] is None:
        return None

    if needs_rehash(user["password_hash"]):
        replacement = hash_password(password)
        with open_connection() as connection:
            connection.execute(
                """
                UPDATE identity.users
                SET password_hash = %s, updated_at = now()
                WHERE id = %s
                """,
                (replacement, user["id"]),
            )
    return {
        "id": user["id"],
        "email": email,
        "display_name": user["display_name"],
    }


def create_session(*, user_id: UUID, client_type: str, user_agent: str | None):
    raw_token = generate_token()
    csrf_token = generate_token() if client_type == "web" else None
    lifetime = (
        WEB_SESSION_SECONDS if client_type == "web" else MOBILE_SESSION_SECONDS
    )
    with open_connection() as connection:
        row = connection.execute(
            """
            INSERT INTO identity.sessions
                (user_id, token_hash, csrf_token_hash, client_type,
                 expires_at, user_agent)
            VALUES (
                %s, %s, %s, %s,
                now() + (%s * interval '1 second'), %s
            )
            RETURNING id, expires_at
            """,
            (
                user_id,
                hash_token(raw_token),
                hash_token(csrf_token) if csrf_token else None,
                client_type,
                lifetime,
                (user_agent or "")[:512] or None,
            ),
        ).fetchone()
    return {
        "id": row[0],
        "token": raw_token,
        "csrf_token": csrf_token,
        "expires_at": row[1],
        "lifetime": lifetime,
    }


def get_session_user(raw_token: str) -> dict[str, Any] | None:
    with open_connection() as connection:
        row = connection.execute(
            """
            SELECT s.id, s.user_id, s.client_type, s.csrf_token_hash,
                   u.email, u.display_name
            FROM identity.sessions AS s
            JOIN identity.users AS u ON u.id = s.user_id
            WHERE s.token_hash = %s AND s.revoked_at IS NULL
              AND s.expires_at > now() AND u.status = 'active'
              AND u.email_verified_at IS NOT NULL
            """,
            (hash_token(raw_token),),
        ).fetchone()
        if row is None:
            return None
        connection.execute(
            "UPDATE identity.sessions SET last_seen_at = now() WHERE id = %s",
            (row[0],),
        )
    return {
        "session_id": row[0],
        "user_id": row[1],
        "client_type": row[2],
        "csrf_token_hash": row[3],
        "email": row[4],
        "display_name": row[5],
    }


def revoke_session(session_id: UUID) -> None:
    with open_connection() as connection:
        connection.execute(
            """
            UPDATE identity.sessions SET revoked_at = now()
            WHERE id = %s AND revoked_at IS NULL
            """,
            (session_id,),
        )


def token_digest_matches(token: str, expected_digest: bytes) -> bool:
    return hmac.compare_digest(hash_token(token), expected_digest)
