from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.identity.dependencies import get_current_user
from backend.app.main import app
from backend.app.registry import permissions, schemas, service

client = TestClient(app)


def _facility(facility_id):
    return {
        "id": facility_id,
        "data_origin": "official",
        "external_identifier": None,
        "name": "Test Community Health Centre",
        "facility_type": "clinic",
        "address": "Test address fixture",
        "latitude": None,
        "longitude": None,
        "phone": None,
        "verification_status": "verified",
        "source_name": "Approved source fixture",
        "source_verified_at": None,
        "is_active": True,
        "is_published": True,
        "created_at": "2026-12-28T00:00:00Z",
        "updated_at": "2026-12-28T00:00:00Z",
    }


def test_public_facility_list_returns_only_directory_records(monkeypatch):
    facility_id = uuid4()
    requested = []
    monkeypatch.setattr(
        service,
        "list_facilities",
        lambda **kwargs: requested.append(kwargs) or [_facility(facility_id)],
    )

    response = client.get("/api/v1/facilities")

    assert response.status_code == 200
    assert response.json()[0]["id"] == str(facility_id)
    assert requested == [{"public_only": True, "search": None}]


def test_facility_search_applies_filters_and_pagination(monkeypatch):
    facility_id = uuid4()
    result = {
        "items": [{**_facility(facility_id), "distance_meters": 1250.5}],
        "total": 41,
        "limit": 10,
        "offset": 20,
    }
    requested = {}
    monkeypatch.setattr(
        service,
        "search_facilities",
        lambda **kwargs: requested.update(kwargs) or result,
    )

    response = client.get(
        "/api/v1/facilities/search",
        params={
            "search": "community",
            "facility_type": "clinic",
            "area": "Tembisa",
            "service_code": "primary-care",
            "latitude": -26.0,
            "longitude": 28.2,
            "radius_m": 10000,
            "limit": 10,
            "offset": 20,
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] == 41
    assert response.json()["items"][0]["distance_meters"] == 1250.5
    assert requested == {
        "search": "community",
        "facility_type": "clinic",
        "area": "Tembisa",
        "service_code": "primary-care",
        "latitude": -26.0,
        "longitude": 28.2,
        "radius_m": 10000,
        "limit": 10,
        "offset": 20,
    }


def test_facility_search_requires_coordinate_pair():
    response = client.get(
        "/api/v1/facilities/search",
        params={"latitude": -26.0},
    )

    assert response.status_code == 422


def test_facility_search_validates_radius_and_page_size():
    too_large = client.get(
        "/api/v1/facilities/search",
        params={"latitude": -26.0, "longitude": 28.2, "radius_m": 90000},
    )
    too_many = client.get(
        "/api/v1/facilities/search",
        params={"limit": 500},
    )

    assert too_large.status_code == 422
    assert too_many.status_code == 422


def test_public_facility_detail_includes_service_verification_metadata(monkeypatch):
    facility_id = uuid4()
    result = _facility(facility_id)
    result["services"] = [
        {
            "id": uuid4(),
            "code": "primary-care",
            "name": "Primary care",
            "description": None,
            "availability_status": "unverified",
            "source_name": None,
            "source_updated_at": None,
            "verified_at": None,
        }
    ]
    monkeypatch.setattr(
        service, "get_facility", lambda requested_id, **kwargs: result
    )

    response = client.get(f"/api/v1/facilities/{facility_id}")

    assert response.status_code == 200
    assert response.json()["services"][0]["availability_status"] == "unverified"


def test_unpublished_facility_is_not_found_publicly(monkeypatch):
    monkeypatch.setattr(service, "get_facility", lambda *args, **kwargs: None)

    response = client.get(f"/api/v1/facilities/{uuid4()}")

    assert response.status_code == 404


def test_facility_create_requires_authentication():
    response = client.post(
        "/api/v1/facilities",
        json={"name": "Demo Clinic", "facility_type": "clinic"},
    )

    assert response.status_code == 401


def test_facility_create_requires_registry_admin(monkeypatch):
    user_id = uuid4()
    app.dependency_overrides[get_current_user] = lambda: {"user_id": user_id}
    monkeypatch.setattr(permissions, "require_registry_admin", lambda user: None)
    monkeypatch.setattr(
        service, "create_facility", lambda **kwargs: _facility(uuid4())
    )
    try:
        response = client.post(
            "/api/v1/facilities",
            json={"name": "Demo Clinic", "facility_type": "clinic"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201


def test_facility_write_scope_is_enforced(monkeypatch):
    user_id, facility_id = uuid4(), uuid4()
    app.dependency_overrides[get_current_user] = lambda: {"user_id": user_id}

    def deny(actor, facility):
        raise HTTPException(
            status_code=403, detail="You are not assigned to this facility."
        )

    monkeypatch.setattr(permissions, "require_facility_write_access", deny)
    try:
        response = client.put(
            f"/api/v1/facilities/{facility_id}",
            json={"name": "Demo Clinic", "facility_type": "clinic"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403


def test_verification_cannot_publish_unverified_facility(monkeypatch):
    app.dependency_overrides[get_current_user] = lambda: {"user_id": uuid4()}
    monkeypatch.setattr(permissions, "require_registry_admin", lambda user: None)
    try:
        response = client.patch(
            f"/api/v1/facilities/{uuid4()}/verification",
            json={
                "data_origin": "official",
                "verification_status": "pending",
                "is_published": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_admin_facility_listing_requires_registry_admin(monkeypatch):
    app.dependency_overrides[get_current_user] = lambda: {"user_id": uuid4()}

    def deny(user_id):
        raise HTTPException(status_code=403, detail="Forbidden.")

    monkeypatch.setattr(permissions, "require_registry_admin", deny)
    try:
        response = client.get("/api/v1/admin/facilities")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403


def test_facility_coordinates_must_be_supplied_together():
    with pytest.raises(ValidationError):
        schemas.FacilityCreate(
            name="Demo Clinic",
            facility_type="clinic",
            latitude=-26.2,
        )



def test_synthetic_facility_cannot_be_verified_or_published(monkeypatch):
    app.dependency_overrides[get_current_user] = lambda: {"user_id": uuid4()}
    monkeypatch.setattr(permissions, "require_registry_admin", lambda user: None)
    try:
        response = client.patch(
            f"/api/v1/facilities/{uuid4()}/verification",
            json={
                "data_origin": "synthetic",
                "verification_status": "verified",
                "is_published": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "Synthetic demonstration facilities" in response.json()["detail"]


def test_demo_facility_list_is_explicitly_labelled_and_scoped(monkeypatch):
    facility = _facility(uuid4())
    facility["data_origin"] = "synthetic"
    requested = {}
    monkeypatch.setattr(
        service,
        "list_facilities",
        lambda **kwargs: requested.update(kwargs) or [facility],
    )

    response = client.get("/api/v1/demo/facilities")

    assert response.status_code == 200
    assert "NOT REAL HEALTHCARE FACILITIES" in response.json()["notice"]
    assert response.json()["items"][0]["data_origin"] == "synthetic"
    assert requested == {
        "public_only": False,
        "search": None,
        "data_origin": "synthetic",
    }


def test_demo_facility_search_uses_synthetic_scope(monkeypatch):
    facility = _facility(uuid4())
    facility["data_origin"] = "synthetic"
    result = {
        "items": [{**facility, "distance_meters": None}],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }
    requested = {}
    monkeypatch.setattr(
        service,
        "search_facilities",
        lambda **kwargs: requested.update(kwargs) or result,
    )

    response = client.get("/api/v1/demo/facilities/search")

    assert response.status_code == 200
    assert response.json()["items"][0]["data_origin"] == "synthetic"
    assert "NOT REAL HEALTHCARE FACILITIES" in response.json()["notice"]
    assert requested["data_origin"] == "synthetic"
