from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.identity.dependencies import get_current_user
from backend.app.registry import permissions, service
from backend.app.registry.errors import database_unavailable
from backend.app.registry.schemas import (
    FacilityServiceUpdate,
    ServiceCreate,
    ServiceResponse,
)

router = APIRouter(prefix="/api/v1", tags=["facility registry"])


@router.get("/services", response_model=list[ServiceResponse])
def read_services() -> list[dict[str, Any]]:
    try:
        return service.list_services(active_only=True)
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None


@router.post(
    "/services", response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_service(
    payload: ServiceCreate,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        return service.create_service(
            actor_user_id=current_user["user_id"],
            values=payload.model_dump(),
        )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=409, detail="A service with this code already exists."
        ) from None
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None


@router.put(
    "/facilities/{facility_id}/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def set_facility_service(
    facility_id: UUID,
    service_id: UUID,
    payload: FacilityServiceUpdate,
    current_user: dict = Depends(get_current_user),
) -> None:
    permissions.require_facility_write_access(
        current_user["user_id"], facility_id
    )
    try:
        updated = service.set_facility_service(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            service_id=service_id,
            values=payload.model_dump(),
        )
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Facility or active service not found.",
        )


@router.delete(
    "/facilities/{facility_id}/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_facility_service(
    facility_id: UUID,
    service_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> None:
    permissions.require_facility_write_access(
        current_user["user_id"], facility_id
    )
    try:
        removed = service.remove_facility_service(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            service_id=service_id,
        )
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if not removed:
        raise HTTPException(status_code=404, detail="Facility service not found.")


