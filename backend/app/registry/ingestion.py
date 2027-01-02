"""Safe, deterministic primitives for authoritative registry ingestion.

Adapters may retrieve data, but only this module's allowlisted output is
eligible for persistence. This module deliberately performs no database writes.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from types import MappingProxyType
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SourceRecord:
    """One facility-level record emitted by an approved source adapter."""

    external_record_id: str
    fields: Mapping[str, object]
    source_url: str | None = None
    source_updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class SourcePolicy:
    """Runtime permission and field policy loaded from registry.data_sources."""

    is_enabled: bool
    permission_status: str
    permission_evidence_uri: str | None
    terms_reviewed_at: datetime | None
    allowed_fields: frozenset[str]
    prohibited_fields: frozenset[str]


@dataclass(frozen=True, slots=True)
class PreparedSourceRecord:
    """Detached source snapshot and its canonical comparison fingerprint."""

    external_record_id: str
    source_payload: Mapping[str, object]
    normalized_payload: Mapping[str, object]
    content_hash: bytes
    source_url: str | None
    source_updated_at: datetime | None


class SourceAdapter(Protocol):
    """Contract implemented by an explicitly onboarded source adapter."""

    @property
    def adapter_version(self) -> str:
        """Return a stable adapter version for import provenance."""

    def fetch_records(self) -> Iterable[SourceRecord]:
        """Yield source records without writing to the registry database."""


def validate_source_policy(policy: SourcePolicy) -> None:
    """Reject imports unless the source's persisted permission gate is valid."""
    if not policy.is_enabled:
        raise ValueError("Source is disabled.")
    if policy.permission_status != "approved":
        raise ValueError("Source permission is not approved.")
    if (
        not policy.permission_evidence_uri
        or not policy.permission_evidence_uri.strip()
    ):
        raise ValueError("Source permission evidence is missing.")
    if policy.terms_reviewed_at is None:
        raise ValueError("Source terms have not been reviewed.")
    if not policy.allowed_fields:
        raise ValueError("Source field allowlist is empty.")
    if policy.allowed_fields & policy.prohibited_fields:
        raise ValueError("Source field policy contains conflicting fields.")
    if any(not field or field.strip() != field for field in policy.allowed_fields):
        raise ValueError("Source allowlist contains an invalid field name.")
    if any(
        not field or field.strip() != field
        for field in policy.prohibited_fields
    ):
        raise ValueError("Source prohibited-field list contains an invalid name.")


def _canonical_payload(payload: Mapping[str, object]) -> bytes:
    try:
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError):
        raise ValueError("Source record contains unsupported field values.") from None
    return encoded.encode("utf-8")


def _is_supported_scalar(value: object) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    return isinstance(value, float) and isfinite(value)


def prepare_source_record(
    record: SourceRecord,
    *,
    policy: SourcePolicy,
) -> PreparedSourceRecord:
    """Allowlist scalar values, preserve them, and hash canonical equivalents."""
    validate_source_policy(policy)

    external_record_id = record.external_record_id.strip()
    if not external_record_id:
        raise ValueError("Source record identifier is missing.")
    if not isinstance(record.fields, Mapping):
        raise TypeError("Source record fields must be a mapping.")

    source_payload: dict[str, object] = {}
    normalized_payload: dict[str, object] = {}
    for field in sorted(policy.allowed_fields):
        if field not in record.fields:
            continue
        value = record.fields[field]
        if not _is_supported_scalar(value):
            raise ValueError(
                f"Source field '{field}' contains an unsupported non-scalar value."
            )
        source_payload[field] = value
        normalized_payload[field] = (
            value.strip() if isinstance(value, str) else value
        )

    canonical = _canonical_payload(normalized_payload)
    return PreparedSourceRecord(
        external_record_id=external_record_id,
        source_payload=MappingProxyType(source_payload),
        normalized_payload=MappingProxyType(normalized_payload),
        content_hash=hashlib.sha256(canonical).digest(),
        source_url=record.source_url,
        source_updated_at=record.source_updated_at,
    )
