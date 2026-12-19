from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import Engine

from app import __version__
from app.auth.dependencies import Public
from app.core.config import Settings, get_settings
from app.core.database import get_engine
from app.schemas.health import HealthResponse, ReadinessResponse
from app.services.readiness import check_readiness

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness", dependencies=[Public])
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        version=__version__, environment=settings.environment, server_time=datetime.now(UTC)
    )


@router.get(
    "/ready",
    summary="Readiness",
    responses={503: {"model": ReadinessResponse, "description": "A dependency is not ready"}},
    dependencies=[Public],
)
def ready(response: Response, engine: Engine = Depends(get_engine)) -> ReadinessResponse:
    result = check_readiness(engine)
    if result.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
