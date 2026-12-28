from fastapi import FastAPI, HTTPException, status

from backend.app.core.config import get_settings
from backend.app.core.database import check_database
from backend.app.identity.router import router as identity_router
from backend.app.registry.router import router as registry_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="SMARTCARE healthcare navigation and coordination API.",
)
app.include_router(identity_router)
app.include_router(registry_router)


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def readiness() -> dict[str, str]:
    if not check_database():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not ready.",
        )
    return {"status": "ready"}
