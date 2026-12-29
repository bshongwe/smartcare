"""Opt-in integration test for the real PostGIS facility discovery query.

Run against a dedicated, migrated test database only:
SMARTCARE_TEST_DATABASE_URL='postgresql://...' \
  python -m pytest -q backend/tests/test_facility_discovery_db.py
"""

from os import environ
from uuid import uuid4

import pytest

from backend.app.core import database
from backend.app.core.config import Settings
from backend.app.registry.facility_service import search_facilities

pytestmark = pytest.mark.skipif(
    not environ.get("SMARTCARE_TEST_DATABASE_URL"),
    reason="Set SMARTCARE_TEST_DATABASE_URL to a dedicated migrated test DB.",
)


def test_postgis_nearby_search_filters_orders_and_excludes_missing_location(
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
    service_code = f"it-{suffix}"
    facility_ids = []

    try:
        with database.open_connection() as connection:
            service_id = connection.execute(
                """
                INSERT INTO registry.services (code, name, is_active)
                VALUES (%s, %s, true)
                RETURNING id
                """,
                (service_code, f"Integration test service {suffix}"),
            ).fetchone()[0]

            # The coordinates are deliberately close enough to be within 5 km.
            # The third record has no location and must not appear in nearby
            # search, even though it offers the same service.
            for name, longitude, latitude in (
                (f"SMARTCARE IT Near {suffix}", 28.0, -26.0),
                (f"SMARTCARE IT Farther {suffix}", 28.01, -26.0),
                (f"SMARTCARE IT No Location {suffix}", None, None),
            ):
                row = connection.execute(
                    """
                    INSERT INTO registry.facilities (
                        name, facility_type, verification_status,
                        is_active, is_published, source_name, location
                    )
                    VALUES (
                        %s, 'clinic', 'verified', true, true,
                        'Automated integration test fixture',
                        CASE WHEN %s::double precision IS NULL THEN NULL
                             ELSE ST_SetSRID(
                                 ST_MakePoint(%s, %s), 4326
                             )::geography
                        END
                    )
                    RETURNING id
                    """,
                    (name, longitude, longitude, latitude),
                ).fetchone()
                facility_id = row[0]
                facility_ids.append(facility_id)
                connection.execute(
                    """
                    INSERT INTO registry.facility_services (
                        facility_id, service_id, availability_status
                    )
                    VALUES (%s, %s, 'unverified')
                    """,
                    (facility_id, service_id),
                )

        result = search_facilities(
            service_code=service_code,
            latitude=-26.0,
            longitude=28.0,
            radius_m=5000,
            limit=10,
            offset=0,
        )

        returned_ids = [item["id"] for item in result["items"]]
        assert result["total"] == 2
        assert returned_ids == facility_ids[:2]
        assert result["items"][0]["distance_meters"] == pytest.approx(0)
        assert result["items"][1]["distance_meters"] > 0
        assert result["items"][0]["distance_meters"] < (
            result["items"][1]["distance_meters"]
        )
    finally:
        with database.open_connection() as connection:
            if facility_ids:
                connection.execute(
                    "DELETE FROM registry.facilities WHERE id = ANY(%s)",
                    (facility_ids,),
                )
            connection.execute(
                "DELETE FROM registry.services WHERE code = %s",
                (service_code,),
            )
