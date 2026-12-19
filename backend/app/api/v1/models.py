"""How well the forecast models predicted data they had not seen."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import Limit, Offset, SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.schemas.backtest import BacktestDetail, BacktestRequest, BacktestScores, BacktestSummary
from app.schemas.cluster import Page
from app.schemas.data import JobRead
from app.services import backtests

router = APIRouter(prefix="/models/performance", tags=["model performance"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Test all models on past data",
    dependencies=[Require(Permission.MODELS_RUN)],
)
def start_backtest(data: BacktestRequest, session: SessionDep) -> JobRead:
    """The result of the finished job holds the `backtest_id`."""
    return JobRead.model_validate(backtests.start(session, data))


@router.get(
    "", summary="List stored tests, newest first", dependencies=[Require(Permission.MODELS_VIEW)]
)
def list_backtests(
    session: SessionDep, limit: Limit = 20, offset: Offset = 0, cluster_id: str | None = None
) -> Page[BacktestSummary]:
    return backtests.list_backtests(session, cluster_id, limit, offset)


@router.get(
    "/{backtest_id}",
    summary="Get the chosen model for every metric and horizon",
    dependencies=[Require(Permission.MODELS_VIEW)],
)
def get_backtest(backtest_id: UUID, session: SessionDep) -> BacktestDetail:
    return backtests.get_backtest(session, backtest_id)


@router.get(
    "/{backtest_id}/scores",
    summary="Get the errors for one metric and horizon",
    dependencies=[Require(Permission.MODELS_VIEW)],
)
def get_scores(
    backtest_id: UUID, metric: str, horizon_days: Annotated[int, Query(ge=1)], session: SessionDep
) -> BacktestScores:
    return backtests.get_scores(session, backtest_id, metric, horizon_days)


@router.delete(
    "/{backtest_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a stored test",
    dependencies=[Require(Permission.MODELS_RUN)],
)
def delete_backtest(backtest_id: UUID, session: SessionDep) -> None:
    backtests.delete_backtest(session, backtest_id)
