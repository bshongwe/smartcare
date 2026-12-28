from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from backend.app.core.database import open_connection
from backend.app.registry.audit import write_audit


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
        write_audit(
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
                    None
                    if values["availability_status"] == "unverified"
                    else datetime.now(UTC)
                ),
            ),
        )
        write_audit(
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
        write_audit(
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
        write_audit(
            connection, actor_user_id=actor_user_id,
            action="facility.manager_assigned", resource_type="facility",
            resource_id=facility_id, facility_id=facility_id,
            metadata={"manager_user_id": str(manager_user_id)},
        )
    return True



