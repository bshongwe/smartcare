from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from backend.app.identity.security import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    )
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Display name is required.")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    client_type: Literal["web", "mobile"] = "web"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    display_name: str


class LoginResponse(BaseModel):
    user: UserResponse
    token_type: Literal["Bearer"] | None = None
    access_token: str | None = None
    expires_at: datetime
