import logging
from typing import Protocol
from urllib.parse import quote

from fastapi import HTTPException, status

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)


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
        url = (
            f"{settings.public_app_url.rstrip('/')}/verify-email"
            f"?token={quote(token)}"
        )
        logger.warning(
            "DEVELOPMENT EMAIL to=%s name=%s verification_url=%s",
            email,
            display_name,
            url,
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
