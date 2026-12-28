from fastapi import APIRouter

from backend.app.registry.demo_router import router as demo_router
from backend.app.registry.facility_router import router as facility_router
from backend.app.registry.service_router import router as service_router

router = APIRouter()
router.include_router(facility_router)
router.include_router(demo_router)
router.include_router(service_router)
