import logging
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.identity.dependencies import get_current_user
from backend.app.registry import permissions, service
from backend.app.registry.schemas import (
    FacilityCreate, FacilityDetailResponse, FacilityManagerAssignment,
    FacilityResponse, FacilityServiceUpdate, FacilityUpdate,
    FacilityStatusUpdate, FacilityVerificationUpdate, ServiceCreate,
    ServiceResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["facility registry"])


def _database_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Facility registry is temporarily unavailable.",
    )


@router.get("/facilities", response_model=list[FacilityResponse])
def read_facilities(
    search: str | None = Query(default=None, max_length=120),
) -> list[dict[str, Any]]:
    try:
        return service.list_facilities(public_only=True, search=search)
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None


@router.get("/admin/facilities", response_model=list[FacilityResponse])
def read_registry_facilities(
    current_user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        return service.list_facilities(public_only=False)
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None


@router.get("/facilities/{facility_id}", response_model=FacilityDetailResponse)
def read_facility(facility_id: UUID) -> dict[str, Any]:
    try:
        facility = service.get_facility(facility_id, public_only=True)
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


@router.get("/services", response_model=list[ServiceResponse])
def read_services() -> list[dict[str, Any]]:
    try:
        return service.list_services(active_only=True)
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None


@router.post(
    "/facilities", response_model=FacilityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_facility(
    payload: FacilityCreate,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        return service.create_facility(
            actor_user_id=current_user["user_id"],
            values=payload.model_dump(),
        )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=409, detail="Facility identifier already exists."
        ) from None
    except (psycopg.Error, RuntimeError):
        logger.exception("Facility creation failed.")
        raise _database_unavailable() from None


@router.put(
    "/facilities/{facility_id}", response_model=FacilityDetailResponse
)
def update_facility(
    facility_id: UUID,
    payload: FacilityUpdate,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    permissions.require_facility_write_access(
        current_user["user_id"], facility_id
    )
    try:
        facility = service.update_facility(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            values=payload.model_dump(),
        )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=409, detail="Facility identifier already exists."
        ) from None
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


@router.patch(
    "/facilities/{facility_id}/verification", response_model=FacilityResponse
)
def verify_facility(
    facility_id: UUID,
    payload: FacilityVerificationUpdate,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    permissions.require_registry_admin(current_user["user_id"])
    if payload.is_published and payload.verification_status != "verified":
        raise HTTPException(
            status_code=422,
            detail="Only verified facilities can be published.",
        )
    try:
        facility = service.update_facility_verification(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            verification_status=payload.verification_status,
            is_published=payload.is_published,
        )
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


@router.patch(
    "/facilities/{facility_id}/status", response_model=FacilityResponse
)
def update_facility_status(
    facility_id: UUID,
    payload: FacilityStatusUpdate,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        facility = service.set_facility_active(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            is_active=payload.is_active,
        )
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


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


@router.post(
    "/facilities/{facility_id}/managers", status_code=status.HTTP_204_NO_CONTENT
)
def assign_facility_manager(
    facility_id: UUID,
    payload: FacilityManagerAssignment,
    current_user: dict = Depends(get_current_user),
) -> None:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        assigned = service.assign_facility_manager(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            manager_user_id=payload.user_id,
        )
    except (psycopg.Error, RuntimeError):
        raise _database_unavailable() from None
    if not assigned:
        raise HTTPException(
            status_code=404,
            detail="Facility or active facility manager not found.",
        )
