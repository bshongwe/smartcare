import secrets
from typing import Any

import psycopg
from fastapi import HTTPException, Request, status

from backend.app.identity.service import get_session_user, token_digest_matches


def get_current_user(request: Request) -> dict[str, Any]:
    authorization = request.headers.get("Authorization", "")
    is_bearer = authorization.startswith("Bearer ")
    raw_token = (
        authorization[7:].strip()
        if is_bearer
        else request.cookies.get("smartcare_session", "")
    )
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user = get_session_user(raw_token)
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expected_client = "mobile" if is_bearer else "web"
    if user["client_type"] != expected_client:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session for this authentication method.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not is_bearer and request.method not in {"GET", "HEAD", "OPTIONS"}:
        cookie = request.cookies.get("smartcare_csrf", "")
        header = request.headers.get("X-CSRF-Token", "")
        expected = user["csrf_token_hash"]
        if (
            user["client_type"] != "web"
            or not cookie
            or not header
            or not secrets.compare_digest(cookie, header)
            or expected is None
            or not token_digest_matches(header, expected)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )
    return user
