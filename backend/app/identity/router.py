import logging

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from backend.app.core.config import get_settings
from backend.app.identity.dependencies import get_current_user
from backend.app.identity.email_delivery import (
    EmailDelivery,
    EmailDeliveryError,
    get_email_delivery,
)
from backend.app.identity.schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserResponse,
    VerifyEmailRequest,
)
from backend.app.identity.service import (
    authenticate_user,
    consume_login_rate_limit,
    create_session,
    register_user,
    revoke_session,
    verify_email_token,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["identity"])


@router.post("/auth/register", status_code=status.HTTP_202_ACCEPTED)
def register(
    payload: RegisterRequest,
    delivery: EmailDelivery = Depends(get_email_delivery),
) -> dict[str, str]:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration is not enabled until email delivery is configured.",
        )
    try:
        token = register_user(
            email=str(payload.email),
            password=payload.password,
            display_name=payload.display_name,
        )
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration service is unavailable.",
        ) from None

    if token is not None:
        try:
            delivery.send_verification(
                email=str(payload.email),
                display_name=payload.display_name,
                token=token,
            )
        except EmailDeliveryError:
            logger.exception("Development verification delivery failed.")

    return {
        "message": (
            "If the address can be registered, verification instructions "
            "will be sent."
        )
    }


@router.post("/auth/verify-email")
def verify_email(payload: VerifyEmailRequest) -> dict[str, str]:
    try:
        verified = verify_email_token(payload.token)
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification service is unavailable.",
        ) from None
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or expired.",
        )
    return {"message": "Email address verified. You can now sign in."}


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    response_model_exclude_none=True,
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> LoginResponse:
    client_ip = request.client.host if request.client else "unknown"
    try:
        blocked = consume_login_rate_limit(
            email=str(payload.email),
            client_ip=client_ip,
        )
        if blocked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many sign-in attempts. Try again later.",
                headers={"Retry-After": "900"},
            )
        user = authenticate_user(
            email=str(payload.email),
            password=payload.password,
        )
    except HTTPException:
        raise
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from None

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password, or account is not verified.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        session = create_session(
            user_id=user["id"],
            client_type=payload.client_type,
            user_agent=request.headers.get("user-agent"),
        )
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from None

    if payload.client_type == "web":
        secure = get_settings().app_env not in {"development", "test"}
        response.set_cookie(
            "smartcare_session",
            session["token"],
            httponly=True,
            secure=secure,
            samesite="lax",
            max_age=session["lifetime"],
            path="/api/v1",
        )
        response.set_cookie(
            "smartcare_csrf",
            session["csrf_token"],
            httponly=False,
            secure=secure,
            samesite="lax",
            max_age=session["lifetime"],
            path="/api/v1",
        )
        return LoginResponse(
            user=UserResponse(
                id=str(user["id"]),
                email=user["email"],
                display_name=user["display_name"],
            ),
            expires_at=session["expires_at"],
        )

    return LoginResponse(
        user=UserResponse(
            id=str(user["id"]),
            email=user["email"],
            display_name=user["display_name"],
        ),
        token_type="Bearer",
        access_token=session["token"],
        expires_at=session["expires_at"],
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    current_user: dict = Depends(get_current_user),
) -> Response:
    try:
        revoke_session(current_user["session_id"])
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from None
    secure = get_settings().app_env not in {"development", "test"}
    response.delete_cookie(
        "smartcare_session",
        path="/api/v1",
        secure=secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        "smartcare_csrf",
        path="/api/v1",
        secure=secure,
        httponly=False,
        samesite="lax",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/users/me", response_model=UserResponse)
def read_current_user(
    current_user: dict = Depends(get_current_user),
) -> UserResponse:
    return UserResponse(
        id=str(current_user["user_id"]),
        email=current_user["email"],
        display_name=current_user["display_name"],
    )
