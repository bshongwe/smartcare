from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Query

from backend.app.registry import service
from backend.app.registry.errors import database_unavailable
from backend.app.registry.schemas import (
    DEMO_DATA_NOTICE,
    DemoFacilityDetailResponse,
    DemoFacilityListResponse,
    DemoFacilitySearchResponse,
)

router = APIRouter(prefix="/api/v1/demo", tags=["facility demo"])


@router.get("/facilities", response_model=DemoFacilityListResponse)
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


@router.get("/facilities/search", response_model=DemoFacilitySearchResponse)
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
    "/facilities/{facility_id}",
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
