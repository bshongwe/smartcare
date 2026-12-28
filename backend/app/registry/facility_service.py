from typing import Any
from uuid import UUID

from backend.app.core.database import open_connection
from backend.app.registry.audit import write_audit


FACILITY_COLUMNS = """
    id, external_identifier, name, facility_type, address,
    ST_Y(location::geometry) AS latitude,
    ST_X(location::geometry) AS longitude,
    phone, verification_status, source_name, source_verified_at,
    is_active, is_published, created_at, updated_at
"""


def _facility_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    keys = (
        "id", "external_identifier", "name", "facility_type", "address",
        "latitude", "longitude", "phone", "verification_status",
        "source_name", "source_verified_at", "is_active", "is_published",
        "created_at", "updated_at",
    )
    return dict(zip(keys, row, strict=True))


def list_facilities(
    *, public_only: bool = True, search: str | None = None
) -> list[dict[str, Any]]:
    filters: list[str] = []
    params: list[Any] = []
    if public_only:
        filters.extend([
            "f.is_active = true",
            "f.is_published = true",
            "f.verification_status = 'verified'",
        ])
    if search:
        filters.append("(f.name ILIKE %s OR f.address ILIKE %s)")
        term = f"%{search.strip()}%"
        params.extend([term, term])
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    with open_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT {FACILITY_COLUMNS}
            FROM registry.facilities AS f {where}
            ORDER BY f.name LIMIT 100
            """,
            params,
        ).fetchall()
    return [_facility_dict(row) for row in rows]


def get_facility(
    facility_id: UUID, *, public_only: bool = True
) -> dict[str, Any] | None:
    visibility = (
        "AND is_active = true AND is_published = true "
        "AND verification_status = 'verified'" if public_only else ""
    )
    with open_connection() as connection:
        row = connection.execute(
            f"SELECT {FACILITY_COLUMNS} FROM registry.facilities "
            f"WHERE id = %s {visibility}",
            (facility_id,),
        ).fetchone()
        if row is None:
            return None
        facility = _facility_dict(row)
        services = connection.execute(
            """
            SELECT s.id, s.code, s.name, s.description,
                   fs.availability_status, fs.source_name,
                   fs.source_updated_at, fs.verified_at
            FROM registry.facility_services AS fs
            JOIN registry.services AS s ON s.id = fs.service_id
            WHERE fs.facility_id = %s AND s.is_active = true
            ORDER BY s.name
            """,
            (facility_id,),
        ).fetchall()
    keys = (
        "id", "code", "name", "description", "availability_status",
        "source_name", "source_updated_at", "verified_at",
    )
    facility["services"] = [
        dict(zip(keys, item, strict=True)) for item in services
    ]
    return facility


def create_facility(
    *, actor_user_id: UUID, values: dict[str, Any]
) -> dict[str, Any]:
    with open_connection() as connection:
        row = connection.execute(
            """
            INSERT INTO registry.facilities
                (external_identifier, name, facility_type, address,
                 location, phone, source_name)
            VALUES (
                %s, %s, %s, %s,
                CASE WHEN %s::double precision IS NULL THEN NULL
                     ELSE ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                END, %s, %s
            )
            RETURNING id
            """,
            (
                values["external_identifier"], values["name"],
                values["facility_type"], values["address"],
                values["longitude"], values["longitude"],
                values["latitude"], values["phone"], values["source_name"],
            ),
        ).fetchone()
        facility_id = row[0]
        write_audit(
            connection, actor_user_id=actor_user_id,
            action="facility.created", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
        )
    result = get_facility(facility_id, public_only=False)
    assert result is not None
    return result


def update_facility(
    *, actor_user_id: UUID, facility_id: UUID, values: dict[str, Any]
) -> dict[str, Any] | None:
    with open_connection() as connection:
        row = connection.execute(
            """
            UPDATE registry.facilities
            SET external_identifier = %s, name = %s, facility_type = %s,
                address = %s,
                location = CASE WHEN %s::double precision IS NULL THEN NULL
                    ELSE ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                END,
                phone = %s, source_name = %s, updated_at = now()
            WHERE id = %s RETURNING id
            """,
            (
                values["external_identifier"], values["name"],
                values["facility_type"], values["address"],
                values["longitude"], values["longitude"],
                values["latitude"], values["phone"], values["source_name"],
                facility_id,
            ),
        ).fetchone()
        if row is None:
            return None
        write_audit(
            connection, actor_user_id=actor_user_id,
            action="facility.updated", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
        )
    return get_facility(facility_id, public_only=False)


def update_facility_verification(
    *, actor_user_id: UUID, facility_id: UUID,
    verification_status: str, is_published: bool,
) -> dict[str, Any] | None:
    with open_connection() as connection:
        row = connection.execute(
            """
            UPDATE registry.facilities
            SET verification_status = %s, is_published = %s,
                is_active = CASE WHEN %s THEN true ELSE is_active END,
                source_verified_at = CASE
                    WHEN %s = 'verified' THEN now()
                    ELSE source_verified_at END,
                updated_at = now()
            WHERE id = %s RETURNING id
            """,
            (
                verification_status, is_published, is_published,
                verification_status, facility_id,
            ),
        ).fetchone()
        if row is None:
            return None
        write_audit(
            connection, actor_user_id=actor_user_id,
            action="facility.verification_updated", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
            metadata={
                "verification_status": verification_status,
                "is_published": is_published,
            },
        )
    return get_facility(facility_id, public_only=False)


def set_facility_active(
    *, actor_user_id: UUID, facility_id: UUID, is_active: bool
) -> dict[str, Any] | None:
    with open_connection() as connection:
        row = connection.execute(
            """
            UPDATE registry.facilities
            SET is_active = %s,
                is_published = CASE WHEN %s THEN is_published ELSE false END,
                updated_at = now()
            WHERE id = %s
            RETURNING id
            """,
            (is_active, is_active, facility_id),
        ).fetchone()
        if row is None:
            return None
        write_audit(
            connection,
            actor_user_id=actor_user_id,
            action="facility.status_updated",
            resource_type="facility",
            resource_id=facility_id,
            facility_id=facility_id,
            metadata={"is_active": is_active},
        )
    return get_facility(facility_id, public_only=False)
