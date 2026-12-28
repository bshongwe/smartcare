"""Public service facade for the facility registry API."""

from backend.app.registry.catalog_service import (
    assign_facility_manager,
    create_service,
    list_services,
    remove_facility_service,
    set_facility_service,
)
from backend.app.registry.facility_service import (
    create_facility,
    get_facility,
    list_facilities,
    search_facilities,
    set_facility_active,
    update_facility,
    update_facility_verification,
)

__all__ = [
    "assign_facility_manager",
    "create_facility",
    "create_service",
    "get_facility",
    "list_facilities",
    "list_services",
    "remove_facility_service",
    "search_facilities",
    "set_facility_active",
    "set_facility_service",
    "update_facility",
    "update_facility_verification",
]
