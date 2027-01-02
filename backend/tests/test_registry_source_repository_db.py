"""Opt-in integration checks for governed source-catalog persistence."""

from os import environ
from uuid import uuid4

import pytest

from backend.app.core import database
from backend.app.core.config import Settings
from backend.app.registry.source_catalog import SourceRegistration
from backend.app.registry.source_repository import create_source, list_sources

pytestmark = pytest.mark.skipif(
    not environ.get("SMARTCARE_TEST_DATABASE_URL"),
    reason="Set SMARTCARE_TEST_DATABASE_URL to a dedicated migrated test DB.",
)


def test_source_registration_persists_governance_and_audit(monkeypatch):
    database_url = environ["SMARTCARE_TEST_DATABASE_URL"]
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            database_url=database_url,
            db_connect_timeout_seconds=20,
        ),
    )
    suffix = uuid4().hex
    with database.open_connection() as connection:
        user_id = connection.execute(
            """
            INSERT INTO identity.users (
                email, password_hash, display_name, status, email_verified_at
            )
            VALUES (%s, 'integration-test-hash', 'Source Catalog Test',
                'active', now())
            RETURNING id
            """,
            (f"source-catalog-{suffix}@example.invalid",),
        ).fetchone()[0]

    source = SourceRegistration(
        code=f"test_source_{suffix[:12]}",
        name="Source catalog integration test",
        owner="SMARTCARE test",
        landing_url="https://example.invalid/source",
        access_method="manual",
        permission_status="approved",
        permission_evidence_uri="https://example.invalid/permission",
        terms_reviewed_at=__import__("datetime").datetime.now(
            __import__("datetime").UTC
        ),
        allowed_fields=frozenset({"name", "address"}),
        prohibited_fields=frozenset({"staff_email"}),
        attribution_text="Test source attribution",
        permitted_use="Integration test only",
        refresh_expectation="Review quarterly",
        reviewed_by=str(user_id),
    )

    source_id = None
    try:
        created = create_source(actor_user_id=user_id, source=source)
        source_id = created["id"]

        assert created["code"] == source.code
        assert created["permission_reviewed_by"] == user_id
        assert created["refresh_policy"] == {"expectation": "Review quarterly"}
        assert created["is_enabled"] is False
        assert any(
            item["id"] == source_id for item in list_sources()
        )

        with database.open_connection() as connection:
            audit = connection.execute(
                """
                SELECT action, resource_type
                FROM audit.events
                WHERE resource_id = %s
                ORDER BY occurred_at DESC
                LIMIT 1
                """,
                (source_id,),
            ).fetchone()
            assert audit == ("registry.source_registered", "registry_data_source")
    finally:
        with database.open_connection() as connection:
            if source_id is not None:
                connection.execute(
                    """
                    DELETE FROM audit.events
                    WHERE resource_type = 'registry_data_source'
                      AND resource_id = %s
                    """,
                    (source_id,),
                )
                connection.execute(
                    "DELETE FROM registry.data_sources WHERE id = %s",
                    (source_id,),
                )
            connection.execute(
                "DELETE FROM identity.users WHERE id = %s",
                (user_id,),
            )
