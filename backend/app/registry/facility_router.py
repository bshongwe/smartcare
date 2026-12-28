import logging
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.identity.dependencies import get_current_user
from backend.app.registry import permissions, service
from backend.app.registry.errors import database_unavailable
from backend.app.registry.schemas import (
    DEMO_DATA_NOTICE,
    DemoFacilityDetailResponse,
    DemoFacilityListResponse,
    DemoFacilitySearchResponse,
    FacilityCreate,
    FacilityDetailResponse,
    FacilityManagerAssignment,
    FacilityResponse,
    FacilitySearchResponse,
    FacilityStatusUpdate,
    FacilityUpdate,
    FacilityVerificationUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["facility registry"])


@router.get("/facilities", response_model=list[FacilityResponse])
def read_facilities(
    search: str | None = Query(default=None, max_length=120),
) -> list[dict[str, Any]]:
    try:
        return service.list_facilities(public_only=True, search=search)
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None


@router.get("/facilities/search", response_model=FacilitySearchResponse)
def search_public_facilities(
    search: str | None = Query(default=None, max_length=120),
    facility_type: str | None = Query(default=None, max_length=80),
    area: str | None = Query(default=None, max_length=120),
    service_code: str | None = Query(default=None, max_length=80),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    radius_m: int = Query(default=5000, ge=100, le=50000),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422,
            detail="Latitude and longitude must be provided together.",
        )
    try:
        return service.search_facilities(
            search=search,
            facility_type=facility_type,
            area=area,
            service_code=service_code,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
            limit=limit,
            offset=offset,
        )
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None


@router.get(
    "/demo/facilities", response_model=DemoFacilityListResponse
)
def read_demo_facilities(
    search: str | None = Query(default=None, max_length=120),
) -> dict[str, Any]:
    try:
        items = service.list_facilities(
            public_only=False,
            search=search,
            data_origin="synthetic",
        )
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None
    return {"notice": DEMO_DATA_NOTICE, "items": items}


@router.get(
    "/demo/facilities/search", response_model=DemoFacilitySearchResponse
)
def search_demo_facilities(
    search: str | None = Query(default=None, max_length=120),
    facility_type: str | None = Query(default=None, max_length=80),
    area: str | None = Query(default=None, max_length=120),
    service_code: str | None = Query(default=None, max_length=80),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    radius_m: int = Query(default=5000, ge=100, le=50000),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422,
            detail="Latitude and longitude must be provided together.",
        )
    try:
        result = service.search_facilities(
            search=search,
            facility_type=facility_type,
            area=area,
            service_code=service_code,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
            limit=limit,
            offset=offset,
            data_origin="synthetic",
        )
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None
    return {"notice": DEMO_DATA_NOTICE, **result}


@router.get(
    "/demo/facilities/{facility_id}",
    response_model=DemoFacilityDetailResponse,
)
def read_demo_facility(facility_id: UUID) -> dict[str, Any]:
    try:
        facility = service.get_facility(
            facility_id,
            public_only=False,
            data_origin="synthetic",
        )
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Demo facility not found.")
    return {"notice": DEMO_DATA_NOTICE, "facility": facility}


@router.get("/admin/facilities", response_model=list[FacilityResponse])
def read_registry_facilities(
    current_user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    permissions.require_registry_admin(current_user["user_id"])
    try:
        return service.list_facilities(public_only=False)
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None


@router.get("/facilities/{facility_id}", response_model=FacilityDetailResponse)
def read_facility(facility_id: UUID) -> dict[str, Any]:
    try:
        facility = service.get_facility(facility_id, public_only=True)
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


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
        raise database_unavailable() from None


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
        raise database_unavailable() from None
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
    if payload.data_origin == "synthetic" and (
        payload.verification_status == "verified" or payload.is_published
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Synthetic demonstration facilities cannot be verified "
                "or published."
            ),
        )
    if payload.is_published and (
        payload.verification_status != "verified"
        or payload.data_origin != "official"
    ):
        raise HTTPException(
            status_code=422,
            detail="Only verified facilities can be published.",
        )
    try:
        facility = service.update_facility_verification(
            actor_user_id=current_user["user_id"],
            facility_id=facility_id,
            data_origin=payload.data_origin,
            verification_status=payload.verification_status,
            is_published=payload.is_published,
        )
    except psycopg.errors.CheckViolation:
        raise HTTPException(
            status_code=409,
            detail="Facility data origin cannot be changed after classification.",
        ) from None
    except (psycopg.Error, RuntimeError):
        raise database_unavailable() from None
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
        raise database_unavailable() from None
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility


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
        raise database_unavailable() from None
    if not assigned:
        raise HTTPException(
            status_code=404,
            detail="Facility or active facility manager not found.",
        )
