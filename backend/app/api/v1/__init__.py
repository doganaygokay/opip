from fastapi import APIRouter

from app.api.v1 import (
    auth,
    clusters,
    data,
    events,
    forecasts,
    health,
    metrics,
    models,
    optimization,
)

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(clusters.router)
router.include_router(data.router)
router.include_router(metrics.router)
router.include_router(forecasts.router)
router.include_router(models.router)
router.include_router(events.router)
router.include_router(optimization.router)
