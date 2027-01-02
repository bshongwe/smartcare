"""Persistence operations for governed authoritative source definitions."""

from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from backend.app.core.database import open_connection
from backend.app.registry.audit import write_audit
from backend.app.registry.source_catalog import (
    SourceRegistration,
    validate_source_registration,
)


def _refresh_policy(expectation: str | None) -> dict[str, str]:
    if expectation is None:
        return {}
    return {"expectation": expectation.strip()}


def create_source(
    *,
    actor_user_id: UUID,
    source: SourceRegistration,
) -> dict[str, Any]:
    """Persist one validated source definition and its audit event atomically."""
    validate_source_registration(source)
    if source.created_by and source.created_by != str(actor_user_id):
        raise ValueError("Source creator must match the authenticated actor.")

    with open_connection() as connection:
        row = connection.execute(
            """
            INSERT INTO registry.data_sources (
                code, name, owner, landing_url, endpoint, access_method,
                permission_status, permission_evidence_uri, terms_reviewed_at,
                permission_reviewed_by, allowed_fields, prohibited_fields,
                attribution_text, permitted_use, refresh_policy,
                credential_secret_ref, is_enabled, created_by, updated_by
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            RETURNING id, code, name, owner, landing_url, endpoint,
                access_method, permission_status, permission_evidence_uri,
                terms_reviewed_at, permission_reviewed_by, allowed_fields,
                prohibited_fields, attribution_text, permitted_use,
                refresh_policy, credential_secret_ref, is_enabled,
                created_at, updated_at
            """,
            (
                source.code,
                source.name.strip(),
                source.owner.strip(),
                source.landing_url,
                source.endpoint,
                source.access_method,
                source.permission_status,
                source.permission_evidence_uri,
                source.terms_reviewed_at,
                UUID(source.reviewed_by) if source.reviewed_by else None,
                list(sorted(source.allowed_fields)),
                list(sorted(source.prohibited_fields)),
                source.attribution_text,
                source.permitted_use,
                Jsonb(_refresh_policy(source.refresh_expectation)),
                source.credential_secret_ref,
                source.is_enabled,
                actor_user_id,
                actor_user_id,
            ),
        ).fetchone()
        source_id = row[0]
        write_audit(
            connection,
            actor_user_id=actor_user_id,
            action="registry.source_registered",
            resource_type="registry_data_source",
            resource_id=source_id,
            metadata={
                "source_code": source.code,
                "permission_status": source.permission_status,
                "is_enabled": source.is_enabled,
            },
        )

    keys = (
        "id", "code", "name", "owner", "landing_url", "endpoint",
        "access_method", "permission_status", "permission_evidence_uri",
        "terms_reviewed_at", "permission_reviewed_by", "allowed_fields",
        "prohibited_fields", "attribution_text", "permitted_use",
        "refresh_policy", "credential_secret_ref", "is_enabled",
        "created_at", "updated_at",
    )
    return dict(zip(keys, row, strict=True))


def list_sources(*, include_disabled: bool = True) -> list[dict[str, Any]]:
    """List source definitions without exposing credential values."""
    where = "" if include_disabled else "WHERE is_enabled = true"
    with open_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT id, code, name, owner, landing_url, endpoint,
                access_method, permission_status, permission_evidence_uri,
                terms_reviewed_at, permission_reviewed_by, allowed_fields,
                prohibited_fields, attribution_text, permitted_use,
                refresh_policy, credential_secret_ref, is_enabled,
                created_at, updated_at
            FROM registry.data_sources
            {where}
            ORDER BY name, code
            LIMIT 200
            """
        ).fetchall()
    keys = (
        "id", "code", "name", "owner", "landing_url", "endpoint",
        "access_method", "permission_status", "permission_evidence_uri",
        "terms_reviewed_at", "permission_reviewed_by", "allowed_fields",
        "prohibited_fields", "attribution_text", "permitted_use",
        "refresh_policy", "credential_secret_ref", "is_enabled",
        "created_at", "updated_at",
    )
    return [dict(zip(keys, row, strict=True)) for row in rows]
