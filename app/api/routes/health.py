"""Outside /api/v1 on purpose: health checks have no token."""

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok", version=settings.app_version)
