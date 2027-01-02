"""Validated source-catalog definitions for authoritative registry onboarding."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

AccessMethod = Literal["manual", "file", "rest", "gis", "standards_api"]
PermissionStatus = Literal["pending", "approved", "restricted", "denied", "expired"]

_SOURCE_CODE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
_ACCESS_METHODS = {"manual", "file", "rest", "gis", "standards_api"}
_PERMISSION_STATUSES = {"pending", "approved", "restricted", "denied", "expired"}
_CREDENTIAL_QUERY_KEYS = {
    "apikey",
    "accesskey",
    "accesstoken",
    "auth",
    "authorization",
    "clientsecret",
    "credential",
    "key",
    "password",
    "secret",
    "signature",
    "token",
}


@dataclass(frozen=True, slots=True)
class SourceRegistration:
    """Proposed registry source configuration; not a credential container."""

    code: str
    name: str
    owner: str
    landing_url: str
    access_method: AccessMethod
    permission_status: PermissionStatus
    permission_evidence_uri: str | None
    terms_reviewed_at: datetime | None
    allowed_fields: frozenset[str]
    prohibited_fields: frozenset[str]
    attribution_text: str | None
    permitted_use: str | None
    refresh_expectation: str | None
    endpoint: str | None = None
    credential_secret_ref: str | None = None
    is_enabled: bool = False
    created_by: str | None = None
    reviewed_by: str | None = None


def _has_credential_query(parsed_query: str) -> bool:
    for key, _ in parse_qsl(parsed_query, keep_blank_values=True):
        normalized = re.sub(r"[-_]", "", key).lower()
        if normalized in _CREDENTIAL_QUERY_KEYS:
            return True
        if normalized.endswith(
            (
                "apikey",
                "auth",
                "accesskey",
                "accesstoken",
                "authorization",
                "clientsecret",
                "credential",
                "password",
                "secret",
                "signature",
                "token",
            )
        ):
            return True
    return False


def _validate_web_uri(value: str, label: str) -> None:
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid HTTP(S) URL.") from exc

    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.netloc
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or _has_credential_query(parsed.query)
    ):
        raise ValueError(f"{label} must be an HTTP(S) URL without credentials.")


def validate_source_registration(source: SourceRegistration) -> None:
    """Validate onboarding metadata and the source activation permission gate."""
    if not _SOURCE_CODE.fullmatch(source.code):
        raise ValueError("Source code must be a stable lowercase identifier.")
    for value, label in (
        (source.name, "Source name"),
        (source.owner, "Source owner"),
    ):
        if not value or not value.strip():
            raise ValueError(f"{label} is required.")

    _validate_web_uri(source.landing_url, "Source landing page")
    if source.endpoint is not None:
        _validate_web_uri(source.endpoint, "Source endpoint")
    if source.access_method not in _ACCESS_METHODS:
        raise ValueError("Source access method is unsupported.")
    if source.permission_status not in _PERMISSION_STATUSES:
        raise ValueError("Source permission status is unsupported.")

    if source.allowed_fields & source.prohibited_fields:
        raise ValueError("Source field policy contains conflicting fields.")
    for field in source.allowed_fields | source.prohibited_fields:
        if not field or field.strip() != field:
            raise ValueError("Source field policy contains an invalid field name.")

    if source.credential_secret_ref is not None:
        secret_ref = source.credential_secret_ref.strip()
        if not secret_ref or "://" in secret_ref or any(
            marker in secret_ref.lower()
            for marker in ("password=", "token=", "api_key=")
        ):
            raise ValueError("Credential reference must be a secret name, not a value.")

    if source.permission_status == "approved":
        if not source.permission_evidence_uri:
            raise ValueError("Approved source requires permission evidence.")
        _validate_web_uri(source.permission_evidence_uri, "Permission evidence")
        if not source.terms_reviewed_at:
            raise ValueError("Approved source requires a terms review and reviewer.")
        if not source.reviewed_by or not source.reviewed_by.strip():
            raise ValueError("Approved source requires a terms review and reviewer.")

    if source.is_enabled:
        if source.permission_status != "approved":
            raise ValueError("Only approved sources can be enabled.")
        if not source.allowed_fields:
            raise ValueError("Enabled source requires a field allowlist.")
        if not source.attribution_text or not source.attribution_text.strip():
            raise ValueError("Enabled source requires attribution text.")
        if not source.permitted_use or not source.permitted_use.strip():
            raise ValueError("Enabled source requires documented permitted use.")
        if not source.refresh_expectation or not source.refresh_expectation.strip():
            raise ValueError("Enabled source requires a refresh expectation.")
