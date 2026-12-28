from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from backend.app.core.database import open_connection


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


def _audit(
    connection: psycopg.Connection,
    *,
    actor_user_id: UUID,
    action: str,
    resource_type: str,
    resource_id: UUID,
    facility_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    connection.execute(
        """
        INSERT INTO audit.events
            (actor_user_id, action, resource_type, resource_id,
             facility_id, outcome, metadata)
        VALUES (%s, %s, %s, %s, %s, 'success', %s)
        """,
        (
            actor_user_id, action, resource_type, resource_id, facility_id,
            Jsonb(metadata or {}),
        ),
    )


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
                CASE WHEN %s IS NULL THEN NULL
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
        _audit(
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
                location = CASE WHEN %s IS NULL THEN NULL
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
        _audit(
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
        _audit(
            connection, actor_user_id=actor_user_id,
            action="facility.verification_updated", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
            metadata={
                "verification_status": verification_status,
                "is_published": is_published,
            },
        )
    return get_facility(facility_id, public_only=False)


def list_services(*, active_only: bool = True) -> list[dict[str, Any]]:
    where = "WHERE is_active = true" if active_only else ""
    with open_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT id, code, name, description, is_active, created_at
            FROM registry.services {where} ORDER BY name LIMIT 200
            """
        ).fetchall()
    keys = ("id", "code", "name", "description", "is_active", "created_at")
    return [dict(zip(keys, row, strict=True)) for row in rows]


def create_service(
    *, actor_user_id: UUID, values: dict[str, Any]
) -> dict[str, Any]:
    with open_connection() as connection:
        row = connection.execute(
            """
            INSERT INTO registry.services (code, name, description)
            VALUES (%s, %s, %s)
            RETURNING id, code, name, description, is_active, created_at
            """,
            (values["code"], values["name"], values["description"]),
        ).fetchone()
        _audit(
            connection, actor_user_id=actor_user_id,
            action="service.created", resource_type="service",
            resource_id=row[0],
        )
    keys = ("id", "code", "name", "description", "is_active", "created_at")
    return dict(zip(keys, row, strict=True))


def set_facility_service(
    *, actor_user_id: UUID, facility_id: UUID, service_id: UUID,
    values: dict[str, Any],
) -> bool:
    with open_connection() as connection:
        facility = connection.execute(
            "SELECT 1 FROM registry.facilities WHERE id = %s",
            (facility_id,),
        ).fetchone()
        service = connection.execute(
            "SELECT 1 FROM registry.services WHERE id = %s AND is_active",
            (service_id,),
        ).fetchone()
        if facility is None or service is None:
            return False
        connection.execute(
            """
            INSERT INTO registry.facility_services
                (facility_id, service_id, availability_status,
                 source_name, source_updated_at, verified_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (facility_id, service_id) DO UPDATE SET
                availability_status = EXCLUDED.availability_status,
                source_name = EXCLUDED.source_name,
                source_updated_at = EXCLUDED.source_updated_at,
                verified_at = EXCLUDED.verified_at
            """,
            (
                facility_id, service_id, values["availability_status"],
                values["source_name"],
                values["source_updated_at"],
                (
                    values["verified_at"]
                    if values["availability_status"] == "unverified"
                    else values["verified_at"] or datetime.now(UTC)
                ),
            ),
        )
        _audit(
            connection, actor_user_id=actor_user_id,
            action="facility.service_set", resource_type="facility_service",
            resource_id=service_id, facility_id=facility_id,
            metadata={
                "service_id": str(service_id),
                "availability_status": values["availability_status"],
            },
        )
    return True


def remove_facility_service(
    *, actor_user_id: UUID, facility_id: UUID, service_id: UUID
) -> bool:
    with open_connection() as connection:
        row = connection.execute(
            """
            DELETE FROM registry.facility_services
            WHERE facility_id = %s AND service_id = %s
            RETURNING service_id
            """,
            (facility_id, service_id),
        ).fetchone()
        if row is None:
            return False
        _audit(
            connection, actor_user_id=actor_user_id,
            action="facility.service_removed", resource_type="facility_service",
            resource_id=service_id, facility_id=facility_id,
            metadata={"service_id": str(service_id)},
        )
    return True


def assign_facility_manager(
    *, actor_user_id: UUID, facility_id: UUID, manager_user_id: UUID
) -> bool:
    with open_connection() as connection:
        facility = connection.execute(
            "SELECT 1 FROM registry.facilities WHERE id = %s",
            (facility_id,),
        ).fetchone()
        manager = connection.execute(
            """
            SELECT 1 FROM identity.user_roles AS ur
            JOIN identity.roles AS r ON r.id = ur.role_id
            JOIN identity.users AS u ON u.id = ur.user_id
            WHERE ur.user_id = %s AND r.code = 'facility_manager'
              AND u.status = 'active'
            """,
            (manager_user_id,),
        ).fetchone()
        if facility is None or manager is None:
            return False
        connection.execute(
            """
            INSERT INTO registry.facility_user_access
                (facility_id, user_id, assigned_by)
            VALUES (%s, %s, %s)
            ON CONFLICT (facility_id, user_id) DO NOTHING
            """,
            (facility_id, manager_user_id, actor_user_id),
        )
        _audit(
            connection, actor_user_id=actor_user_id,
            action="facility.manager_assigned", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
            metadata={"manager_user_id": str(manager_user_id)},
        )
    return True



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
        _audit(
            connection,
            actor_user_id=actor_user_id,
            action="facility.status_updated",
            resource_type="facility",
            resource_id=facility_id,
            facility_id=facility_id,
            metadata={"is_active": is_active},
        )
    return get_facility(facility_id, public_only=False)
