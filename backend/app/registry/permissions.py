from uuid import UUID

import psycopg
from fastapi import HTTPException, status

from backend.app.core.database import open_connection


REGISTRY_ADMIN_ROLES = {"regional_admin", "platform_admin"}


def _roles_for_user(user_id: UUID) -> set[str]:
    try:
        with open_connection() as connection:
            rows = connection.execute(
                """
                SELECT r.code
                FROM identity.user_roles AS ur
                JOIN identity.roles AS r ON r.id = ur.role_id
                WHERE ur.user_id = %s
                """,
                (user_id,),
            ).fetchall()
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authorization service is unavailable.",
        ) from None
    return {row[0] for row in rows}


def require_registry_admin(user_id: UUID) -> None:
    if not (_roles_for_user(user_id) & REGISTRY_ADMIN_ROLES):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registry administrator permission is required.",
        )


def require_facility_write_access(user_id: UUID, facility_id: UUID) -> None:
    roles = _roles_for_user(user_id)
    if roles & REGISTRY_ADMIN_ROLES:
        return
    if "facility_manager" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Facility registry permission is required.",
        )
    try:
        with open_connection() as connection:
            assigned = connection.execute(
                """
                SELECT 1 FROM registry.facility_user_access
                WHERE user_id = %s AND facility_id = %s
                """,
                (user_id, facility_id),
            ).fetchone()
    except (psycopg.Error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authorization service is unavailable.",
        ) from None
    if assigned is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to this facility.",
        )


def require_facility_manager_role(user_id: UUID) -> None:
    if "facility_manager" not in _roles_for_user(user_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The selected user does not have the facility manager role.",
        )
