"""Seed clearly labelled, non-geographic SMARTCARE demo facilities.

Run after migrations with: python -m scripts.seed_demo_data
This script is intentionally disabled in production environments.
"""

from backend.app.core.config import get_settings
from backend.app.core.database import open_connection

DEMO_SOURCE = "Synthetic demonstration data — not a real facility"

SERVICES = (
    ("primary-care", "Primary care", "Synthetic service category for demonstration."),
    ("maternal-child-health", "Maternal and child health", "Synthetic service category for demonstration."),
    ("immunisation", "Immunisation", "Synthetic service category for demonstration."),
    ("chronic-care", "Chronic care follow-up", "Synthetic service category for demonstration."),
    ("family-planning", "Family planning", "Synthetic service category for demonstration."),
    ("hiv-support", "HIV support", "Synthetic service category for demonstration."),
    ("tb-support", "TB support", "Synthetic service category for demonstration."),
    ("emergency-services", "Emergency services", "Synthetic service category for demonstration."),
)

FACILITIES = (
    (
        "SMARTCARE-DEMO-FAC-001",
        "SMARTCARE Demo Primary Care Centre 01",
        "clinic",
        "Synthetic demonstration location 01 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "immunisation", "family-planning"),
    ),
    (
        "SMARTCARE-DEMO-FAC-002",
        "SMARTCARE Demo Community Health Centre 02",
        "community_health_centre",
        "Synthetic demonstration location 02 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "maternal-child-health", "immunisation", "chronic-care"),
    ),
    (
        "SMARTCARE-DEMO-FAC-003",
        "SMARTCARE Demo Chronic Care Clinic 03",
        "clinic",
        "Synthetic demonstration location 03 — not a real address (Ekurhuleni pilot context)",
        ("chronic-care", "primary-care"),
    ),
    (
        "SMARTCARE-DEMO-FAC-004",
        "SMARTCARE Demo Maternal Health Centre 04",
        "community_health_centre",
        "Synthetic demonstration location 04 — not a real address (Ekurhuleni pilot context)",
        ("maternal-child-health", "family-planning"),
    ),
    (
        "SMARTCARE-DEMO-FAC-005",
        "SMARTCARE Demo Wellness Clinic 05",
        "clinic",
        "Synthetic demonstration location 05 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "hiv-support", "tb-support"),
    ),
    (
        "SMARTCARE-DEMO-FAC-006",
        "SMARTCARE Demo District Hospital 06",
        "hospital",
        "Synthetic demonstration location 06 — not a real address (Ekurhuleni pilot context)",
        ("emergency-services", "maternal-child-health", "primary-care"),
    ),
    (
        "SMARTCARE-DEMO-FAC-007",
        "SMARTCARE Demo Community Clinic 07",
        "clinic",
        "Synthetic demonstration location 07 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "immunisation"),
    ),
    (
        "SMARTCARE-DEMO-FAC-008",
        "SMARTCARE Demo Outpatient Centre 08",
        "clinic",
        "Synthetic demonstration location 08 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "chronic-care"),
    ),
    (
        "SMARTCARE-DEMO-FAC-009",
        "SMARTCARE Demo Family Health Centre 09",
        "community_health_centre",
        "Synthetic demonstration location 09 — not a real address (Ekurhuleni pilot context)",
        ("maternal-child-health", "family-planning", "immunisation"),
    ),
    (
        "SMARTCARE-DEMO-FAC-010",
        "SMARTCARE Demo Health Centre 10",
        "community_health_centre",
        "Synthetic demonstration location 10 — not a real address (Ekurhuleni pilot context)",
        ("primary-care", "chronic-care", "hiv-support"),
    ),
)


def seed_demo_data() -> tuple[int, int]:
    settings = get_settings()
    if settings.app_env.strip().lower() in {"prod", "production"}:
        raise RuntimeError("Synthetic demo seeding is disabled in production.")
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required to seed demo data.")

    with open_connection() as connection:
        service_ids = {}
        for code, name, description in SERVICES:
            row = connection.execute(
                """
                INSERT INTO registry.services (code, name, description)
                VALUES (%s, %s, %s)
                ON CONFLICT (code) DO NOTHING
                RETURNING id
                """,
                (code, name, description),
            ).fetchone()
            if row is None:
                row = connection.execute(
                    "SELECT id FROM registry.services WHERE code = %s",
                    (code,),
                ).fetchone()
            if row is None:
                raise RuntimeError(f"Unable to resolve demo service: {code}")
            service_ids[code] = row[0]

        seeded_facilities = 0
        for identifier, name, facility_type, address, service_codes in FACILITIES:
            row = connection.execute(
                """
                INSERT INTO registry.facilities (
                    external_identifier, name, facility_type, address,
                    verification_status, source_name, is_active, is_published,
                    data_origin, location, phone
                )
                VALUES (
                    %s, %s, %s, %s, 'unverified', %s, true, false,
                    'synthetic', NULL, NULL
                )
                ON CONFLICT (external_identifier)
                    WHERE external_identifier IS NOT NULL
                DO UPDATE SET
                    name = EXCLUDED.name,
                    facility_type = EXCLUDED.facility_type,
                    address = EXCLUDED.address,
                    verification_status = 'unverified',
                    source_name = EXCLUDED.source_name,
                    source_verified_at = NULL,
                    is_active = true,
                    is_published = false,
                    data_origin = 'synthetic',
                    location = NULL,
                    phone = NULL,
                    updated_at = now()
                WHERE registry.facilities.data_origin = 'synthetic'
                RETURNING id
                """,
                (identifier, name, facility_type, address, DEMO_SOURCE),
            ).fetchone()
            if row is None:
                raise RuntimeError(
                    "Refusing to overwrite a non-synthetic facility using "
                    f"demo identifier {identifier}."
                )

            facility_id = row[0]
            seeded_facilities += 1
            connection.execute(
                "DELETE FROM registry.facility_services WHERE facility_id = %s",
                (facility_id,),
            )
            for service_code in service_codes:
                connection.execute(
                    """
                    INSERT INTO registry.facility_services (
                        facility_id, service_id, availability_status,
                        source_name, source_updated_at, verified_at
                    )
                    VALUES (%s, %s, 'unverified', %s, NULL, NULL)
                    """,
                    (facility_id, service_ids[service_code], DEMO_SOURCE),
                )

    return seeded_facilities, len(SERVICES)


def main() -> None:
    facility_count, service_count = seed_demo_data()
    print(
        "Seeded "
        f"{facility_count} synthetic facilities and "
        f"{service_count} demonstration service categories. "
        "All facilities remain unverified and unpublished."
    )


if __name__ == "__main__":
    main()
