from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class FacilityCreate(BaseModel):
    external_identifier: str | None = Field(default=None, max_length=120)
    name: str = Field(min_length=2, max_length=200)
    facility_type: str = Field(min_length=2, max_length=80)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    phone: str | None = Field(default=None, max_length=40)
    source_name: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class FacilityUpdate(FacilityCreate):
    pass


class FacilityVerificationUpdate(BaseModel):
    data_origin: Literal["official", "synthetic"]
    verification_status: Literal["pending", "verified", "rejected"]
    is_published: bool = False


class FacilityStatusUpdate(BaseModel):
    is_active: bool


class FacilityResponse(BaseModel):
    id: UUID
    data_origin: Literal["official", "synthetic", "unclassified"] = "unclassified"
    external_identifier: str | None
    name: str
    facility_type: str
    address: str | None
    latitude: float | None
    longitude: float | None
    phone: str | None
    verification_status: str
    source_name: str | None
    source_verified_at: datetime | None
    is_active: bool
    is_published: bool
    created_at: datetime
    updated_at: datetime


class FacilitySearchItem(FacilityResponse):
    distance_meters: float | None = None


class FacilitySearchResponse(BaseModel):
    items: list[FacilitySearchItem]
    total: int
    limit: int
    offset: int


class ServiceCreate(BaseModel):
    code: str = Field(
        min_length=2,
        max_length=80,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)


class ServiceResponse(BaseModel):
    id: UUID
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime


class FacilityServiceUpdate(BaseModel):
    availability_status: Literal[
        "unverified",
        "available",
        "unavailable",
        "temporarily_unavailable",
    ] = "unverified"
    source_name: str | None = Field(default=None, max_length=160)
    source_updated_at: datetime | None = None


class FacilityServiceResponse(BaseModel):
    id: UUID
    code: str
    name: str
    description: str | None
    availability_status: str
    source_name: str | None
    source_updated_at: datetime | None
    verified_at: datetime | None


class FacilityDetailResponse(FacilityResponse):
    services: list[FacilityServiceResponse] = Field(default_factory=list)


class FacilityManagerAssignment(BaseModel):
    user_id: UUID


DEMO_DATA_NOTICE = (
    "SYNTHETIC DEMONSTRATION DATA — NOT REAL HEALTHCARE FACILITIES. "
    "Do not use for care decisions or real-world navigation."
)


class DemoFacilityListResponse(BaseModel):
    notice: str
    items: list[FacilityResponse]


class DemoFacilitySearchResponse(BaseModel):
    notice: str
    items: list[FacilitySearchItem]
    total: int
    limit: int
    offset: int


class DemoFacilityDetailResponse(BaseModel):
    notice: str
    facility: FacilityDetailResponse
