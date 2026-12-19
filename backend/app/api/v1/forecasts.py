"""Capacity forecasts. The worker calculates them."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import Limit, Offset, SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.schemas.cluster import Page
from app.schemas.data import JobRead
from app.schemas.forecast import ForecastChart, ForecastDetail, ForecastRequest, ForecastSummary
from app.services import forecasts

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Calculate a forecast",
    dependencies=[Require(Permission.FORECASTS_RUN)],
)
def start_forecast(data: ForecastRequest, session: SessionDep) -> JobRead:
    """The result of the finished job holds the `forecast_id`."""
    return JobRead.model_validate(forecasts.start(session, data))


@router.get(
    "",
    summary="List stored forecasts, newest first",
    dependencies=[Require(Permission.FORECASTS_VIEW)],
)
def list_forecasts(
    session: SessionDep, limit: Limit = 20, offset: Offset = 0, cluster_id: str | None = None
) -> Page[ForecastSummary]:
    return forecasts.list_forecasts(session, cluster_id, limit, offset)


@router.get(
    "/{forecast_id}",
    summary="Get growth, threshold dates and node requirement",
    dependencies=[Require(Permission.FORECASTS_VIEW)],
)
def get_forecast(forecast_id: UUID, session: SessionDep) -> ForecastDetail:
    return forecasts.get_forecast(session, forecast_id)


@router.get(
    "/{forecast_id}/chart",
    summary="History and forecast of one metric",
    dependencies=[Require(Permission.FORECASTS_VIEW)],
)
def get_chart(
    forecast_id: UUID,
    metric: str,
    session: SessionDep,
    history_days: Annotated[int | None, Query(ge=1, le=4000)] = None,
    max_points: Annotated[int, Query(ge=10, le=2000)] = 600,
) -> ForecastChart:
    return forecasts.chart(session, forecast_id, metric, history_days, max_points)


@router.delete(
    "/{forecast_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a stored forecast",
    dependencies=[Require(Permission.FORECASTS_RUN)],
)
def delete_forecast(forecast_id: UUID, session: SessionDep) -> None:
    forecasts.delete_forecast(session, forecast_id)
