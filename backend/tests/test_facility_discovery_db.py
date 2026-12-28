"""Opt-in integration test for the real PostGIS facility discovery query.

Run against a dedicated, migrated test database only:
SMARTCARE_TEST_DATABASE_URL='postgresql://...' \
  python -m pytest -q backend/tests/test_facility_discovery_db.py
"""

from os import environ
from uuid import uuid4

import psycopg
import pytest

from backend.app.core.config import Settings
from backend.app.core import database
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
        lambda: Settings(database_url=database_url),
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
                        is_active, is_published, source_name, location,
                        data_origin
                    )
                    VALUES (
                        %s, 'clinic', 'verified', true, true,
                        'Automated integration test fixture',
                        CASE WHEN %s::double precision IS NULL THEN NULL
                             ELSE ST_SetSRID(
                                 ST_MakePoint(%s, %s), 4326
                             )::geography
                        END,
                        'official'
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



def test_synthetic_facilities_are_separate_from_public_directory(monkeypatch):
    from backend.app.registry.facility_service import (
        get_facility,
        list_facilities,
    )

    database_url = environ["SMARTCARE_TEST_DATABASE_URL"]
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(database_url=database_url),
    )

    suffix = uuid4().hex
    marker = f"SMARTCARE IT Synthetic {suffix}"
    facility_id = None
    service_code = f"it-demo-{suffix}"

    try:
        with database.open_connection() as connection:
            service_id = connection.execute(
                """
                INSERT INTO registry.services (code, name, is_active)
                VALUES (%s, %s, true)
                RETURNING id
                """,
                (service_code, f"Integration test demo service {suffix}"),
            ).fetchone()[0]
            facility_id = connection.execute(
                """
                INSERT INTO registry.facilities (
                    name, facility_type, verification_status,
                    is_active, is_published, source_name, data_origin
                )
                VALUES (
                    %s, 'clinic', 'unverified', true, false,
                    'Synthetic demonstration data — not a real facility',
                    'synthetic'
                )
                RETURNING id
                """,
                (marker,),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO registry.facility_services (
                    facility_id, service_id, availability_status,
                    source_name
                )
                VALUES (
                    %s, %s, 'unverified',
                    'Synthetic demonstration data — not a real facility'
                )
                """,
                (facility_id, service_id),
            )

        public_list = list_facilities(public_only=True, search=marker)
        demo_list = list_facilities(
            public_only=False,
            search=marker,
            data_origin="synthetic",
        )
        public_search = search_facilities(search=marker)
        demo_search = search_facilities(
            search=marker,
            data_origin="synthetic",
        )

        assert public_list == []
        assert public_search["total"] == 0
        assert len(demo_list) == 1
        assert demo_list[0]["data_origin"] == "synthetic"
        assert demo_search["total"] == 1
        assert demo_search["items"][0]["data_origin"] == "synthetic"
        assert get_facility(facility_id, public_only=True) is None
        assert get_facility(
            facility_id,
            public_only=False,
            data_origin="synthetic",
        )["data_origin"] == "synthetic"

        with pytest.raises(psycopg.errors.CheckViolation):
            with database.open_connection() as connection:
                connection.execute(
                    """
                    UPDATE registry.facilities
                    SET verification_status = 'verified', is_published = true
                    WHERE id = %s
                    """,
                    (facility_id,),
                )

        with pytest.raises(psycopg.errors.CheckViolation):
            with database.open_connection() as connection:
                connection.execute(
                    """
                    UPDATE registry.facilities
                    SET data_origin = 'official'
                    WHERE id = %s
                    """,
                    (facility_id,),
                )
    finally:
        with database.open_connection() as connection:
            if facility_id is not None:
                connection.execute(
                    "DELETE FROM registry.facilities WHERE id = %s",
                    (facility_id,),
                )
            connection.execute(
                "DELETE FROM registry.services WHERE code = %s",
                (service_code,),
            )



def test_demo_seed_is_idempotent_and_never_publishes_records(monkeypatch):
    from scripts import seed_demo_data as demo_seed

    database_url = environ["SMARTCARE_TEST_DATABASE_URL"]
    settings = Settings(database_url=database_url, app_env="test")
    monkeypatch.setattr(database, "get_settings", lambda: settings)
    monkeypatch.setattr(demo_seed, "get_settings", lambda: settings)

    suffix = uuid4().hex
    service_code = f"it-seed-{suffix}"
    identifier = f"SMARTCARE-IT-DEMO-{suffix}"
    monkeypatch.setattr(
        demo_seed,
        "SERVICES",
        ((service_code, "Integration test service", "Synthetic test category."),),
    )
    monkeypatch.setattr(
        demo_seed,
        "FACILITIES",
        ((
            identifier,
            f"SMARTCARE IT Seed {suffix}",
            "clinic",
            "Synthetic integration-test location — not a real address",
            (service_code,),
        ),),
    )

    try:
        assert demo_seed.seed_demo_data() == (1, 1)
        assert demo_seed.seed_demo_data() == (1, 1)

        with database.open_connection() as connection:
            row = connection.execute(
                """
                SELECT id, data_origin, verification_status, is_published,
                       location, phone
                FROM registry.facilities
                WHERE external_identifier = %s
                """,
                (identifier,),
            ).fetchone()
            association_count = connection.execute(
                """
                SELECT count(*)
                FROM registry.facility_services AS fs
                JOIN registry.facilities AS f ON f.id = fs.facility_id
                WHERE f.external_identifier = %s
                """,
                (identifier,),
            ).fetchone()[0]

        assert row is not None
        assert row[1:] == ("synthetic", "unverified", False, None, None)
        assert association_count == 1
    finally:
        with database.open_connection() as connection:
            connection.execute(
                "DELETE FROM registry.facilities WHERE external_identifier = %s",
                (identifier,),
            )
            connection.execute(
                "DELETE FROM registry.services WHERE code = %s",
                (service_code,),
            )
