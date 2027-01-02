"""Opt-in database checks for the authoritative facility provenance schema.

Run against a dedicated, migrated non-production database only:
SMARTCARE_TEST_DATABASE_URL='postgresql://...' \
  python -m pytest -q backend/tests/test_facility_provenance_db.py
"""

from os import environ
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from backend.app.core import database
from backend.app.core.config import Settings

pytestmark = pytest.mark.skipif(
    not environ.get("SMARTCARE_TEST_DATABASE_URL"),
    reason="Set SMARTCARE_TEST_DATABASE_URL to a dedicated migrated test DB.",
)


def test_source_provenance_schema_enforces_version_scoped_immutable_evidence(
    monkeypatch,
):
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
        try:
            user_id = connection.execute(
                """
                INSERT INTO identity.users (
                    email, password_hash, display_name, status,
                    email_verified_at
                )
                VALUES (%s, 'integration-test-hash', 'Registry Test', 'active', now())
                RETURNING id
                """,
                (f"registry-test-{suffix}@example.invalid",),
            ).fetchone()[0]

            facility_id = connection.execute(
                """
                INSERT INTO registry.facilities (
                    name, facility_type, verification_status
                )
                VALUES (%s, 'clinic', 'unverified')
                RETURNING id
                """,
                (f"SMARTCARE provenance test {suffix}",),
            ).fetchone()[0]

            source_id = connection.execute(
                """
                INSERT INTO registry.data_sources (
                    code, name, owner, landing_url, access_method,
                    permission_status, permission_evidence_uri,
                    terms_reviewed_at, allowed_fields, permitted_use,
                    attribution_text, refresh_policy,
                    permission_reviewed_by, is_enabled
                )
                VALUES (
                    %s, 'Integration source', 'SMARTCARE test',
                    'https://example.invalid/source', 'manual',
                    'approved', 'test://permission-evidence', now(),
                    ARRAY['name', 'address'], 'Integration test only',
                    'Test source attribution',
                    '{"expectation": "Review quarterly"}'::jsonb,
                    %s, true
                )
                RETURNING id
                """,
                (f"test-source-{suffix}", user_id),
            ).fetchone()[0]

            batch_id = connection.execute(
                """
                INSERT INTO registry.import_batches (
                    source_id, initiated_by, status, adapter_version
                )
                VALUES (%s, %s, 'running', 'integration-test')
                RETURNING id
                """,
                (source_id, user_id),
            ).fetchone()[0]

            source_record_id = connection.execute(
                """
                INSERT INTO registry.source_records (
                    source_id, external_record_id
                )
                VALUES (%s, %s)
                RETURNING id
                """,
                (source_id, f"external-{suffix}"),
            ).fetchone()[0]

            version_id = connection.execute(
                """
                INSERT INTO registry.source_record_versions (
                    source_record_id, source_id, import_batch_id,
                    content_hash, normalized_payload, adapter_version
                )
                VALUES (%s, %s, %s, %s, %s, 'integration-test')
                RETURNING id
                """,
                (
                    source_record_id,
                    source_id,
                    batch_id,
                    bytes.fromhex("11" * 32),
                    Jsonb({"name": "Verified source assertion"}),
                ),
            ).fetchone()[0]

            connection.execute(
                """
                UPDATE registry.source_records
                SET latest_version_id = %s, workflow_status = 'review_required'
                WHERE id = %s
                """,
                (version_id, source_record_id),
            )

            review_id = connection.execute(
                """
                INSERT INTO registry.source_record_reviews (
                    source_record_version_id, decision, reviewed_by
                )
                VALUES (%s, 'approved', %s)
                RETURNING id
                """,
                (version_id, user_id),
            ).fetchone()[0]

            candidate_id = connection.execute(
                """
                INSERT INTO registry.facility_match_candidates (
                    source_record_version_id, candidate_facility_id,
                    match_method, match_evidence
                )
                VALUES (%s, %s, 'manual_candidate', 'Integration fixture')
                RETURNING id
                """,
                (version_id, facility_id),
            ).fetchone()[0]

            link_id = connection.execute(
                """
                INSERT INTO registry.facility_source_links (
                    facility_id, source_record_id, source_record_version_id,
                    linked_by, is_primary
                )
                VALUES (%s, %s, %s, %s, true)
                RETURNING id
                """,
                (facility_id, source_record_id, version_id, user_id),
            ).fetchone()[0]

            assert connection.execute(
                """
                SELECT latest_version_id, workflow_status
                FROM registry.source_records WHERE id = %s
                """,
                (source_record_id,),
            ).fetchone() == (version_id, "review_required")
            assert candidate_id is not None
            assert link_id is not None

            with (
                pytest.raises(psycopg.Error) as version_error,
                connection.transaction(),
            ):
                    connection.execute(
                        """
                        UPDATE registry.source_record_versions
                        SET normalized_payload = %s
                        WHERE id = %s
                        """,
                        (Jsonb({"name": "Tampered"}), version_id),
                    )
            assert version_error.value.sqlstate == "55000"

            with (
                pytest.raises(psycopg.Error) as review_error,
                connection.transaction(),
            ):
                    connection.execute(
                        """
                        UPDATE registry.source_record_reviews
                        SET decision = 'rejected'
                        WHERE id = %s
                        """,
                        (review_id,),
                    )
            assert review_error.value.sqlstate == "55000"
        finally:
            connection.rollback()
