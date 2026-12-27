import logging
from typing import Protocol

from fastapi import HTTPException, status

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when an email delivery adapter cannot send a message."""


class EmailDelivery(Protocol):
    def send_verification(
        self, *, email: str, display_name: str, token: str
    ) -> None: ...


class ConsoleEmailDelivery:
    """Development-only adapter; never use for real patient accounts."""

    def send_verification(
        self, *, email: str, display_name: str, token: str
    ) -> None:
        settings = get_settings()
        endpoint = (
            f"{settings.api_base_url.rstrip('/')}/api/v1/auth/verify-email"
        )
        logger.warning(
            "DEVELOPMENT EMAIL to=%s name=%s verify_endpoint=POST %s "
            "verification_token=%s",
            email,
            display_name,
            endpoint,
            token,
        )


def get_email_delivery() -> EmailDelivery:
    settings = get_settings()
    if (
        settings.email_delivery_mode == "console"
        and settings.app_env in {"development", "test"}
    ):
        return ConsoleEmailDelivery()

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Email delivery is not configured.",
    )
