"""Starts, calculates and reads backtests. The method is in app/analytics/forecasting."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from datetime import timedelta
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, selectinload

from app.analytics.forecasting.backtest import (
    BASELINES,
    CANDIDATES,
    FIRST_ORIGIN,
    HORIZONS,
    Window,
    common,
    daily_means,
    evaluate,
    evidence,
    origins,
    score,
    usable_windows,
)
from app.analytics.forecasting.backtest import select as select_model
from app.analytics.forecasting.events import Event
from app.analytics.forecasting.models import ForecastModel, InsufficientDataError
from app.auth.principal import in_scope
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.ingestion.catalog import CATALOG, FORECAST_TARGETS
from app.models import BacktestResult, BacktestRun, Cluster, Job, JobType
from app.schemas.backtest import (
    BacktestDetail,
    BacktestRequest,
    BacktestScores,
    BacktestSummary,
    ModelScore,
    ModelSelection,
)
from app.schemas.cluster import DatasetRef, Page
from app.services import events
from app.services.clusters import get_cluster
from app.services.training import DAY, History, read_history, stored_extent
from app.workers.queue import JobAlreadyActiveError, enqueue

Progress = Callable[[float, str], None]


def start(session: Session, data: BacktestRequest) -> Job:
    cluster = get_cluster(session, data.cluster_id)
    stored = stored_extent(session, cluster)
    _check_length((stored.end - stored.start) // timedelta(days=1))
    try:
        job = enqueue(
            session,
            JobType.BACKTEST,
            {
                "cluster_pk": cluster.id,
                "use_events": data.use_events,
                "subject": cluster.cluster_id,
            },
            dedupe_key=f"backtest:{cluster.id}",
        )
    except JobAlreadyActiveError as error:
        raise ConflictError("The models of this cluster are already being tested") from error
    session.commit()
    session.refresh(job)
    return job


def _check_length(days: int) -> None:
    if days <= FIRST_ORIGIN:
        raise InvalidInputError(
            f"Testing needs at least {FIRST_ORIGIN + 1} days of history: {FIRST_ORIGIN} to learn "
            f"from and one to compare with; there are {days}"
        )


def calculate(
    session: Session, job_id: UUID, params: Mapping[str, Any], progress: Progress
) -> BacktestRun:
    """Test every model on every metric. Replaces what an interrupted attempt stored."""
    cluster = session.get(Cluster, int(params["cluster_pk"]))
    if cluster is None or cluster.active_dataset_id is None:
        raise InvalidInputError("This cluster has no data")
    progress(0.01, "Reading measurements")
    history = read_history(session, cluster)
    _check_length(history.days)
    registered = events.chosen(session, cluster, None if params["use_events"] else [])

    metrics = [metric for metric in FORECAST_TARGETS if metric in history.hourly]
    if not metrics:
        raise InsufficientDataError("There are no measurements to test with")
    run = BacktestRun(
        cluster_id=cluster.id,
        dataset_id=cluster.active_dataset_id,
        job_id=job_id,
        data_start=history.first,
        data_end=history.origin,
        events=[event.name for event in registered if event.starts_at < history.origin],
        coverage={
            metric: round(float(np.isfinite(history.hourly[metric]).mean()) * 100, 2)
            for metric in metrics
        },
        selections=[],
    )
    rows: list[dict[str, Any]] = []
    selections: list[ModelSelection] = []
    for index, metric in enumerate(metrics):
        known = events.model_events(registered, metric, history.origin)

        def part(done: float, index: int = index, metric: str = metric) -> None:
            share = 0.02 + 0.95 * (index + done) / len(metrics)
            progress(share, f"Testing forecasts of {metric}")

        results = _test_metric(history, metric, known, part)
        rows += results.rows
        selections += results.selections
    run.selections = [item.model_dump(mode="json") for item in selections]

    progress(0.98, "Saving the results")
    session.execute(delete(BacktestRun).where(BacktestRun.job_id == job_id))
    session.add(run)
    session.flush()
    if rows:
        session.execute(insert(BacktestResult), [row | {"backtest_id": run.id} for row in rows])
    session.commit()
    return run


class _MetricResults:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.selections: list[ModelSelection] = []


def _test_metric(
    history: History,
    metric: str,
    known: tuple[Event, ...],
    progress: Callable[[float], None],
) -> _MetricResults:
    days, values = history.days, history.hourly[metric]
    starts = origins(days)
    horizons = [horizon for horizon in HORIZONS if starts[0] + horizon <= days]
    lengths = usable_windows(days, horizons[0])
    models = (*BASELINES, *CANDIDATES)
    steps = (len(models) + len(CANDIDATES) * len(lengths)) * len(starts)
    done = 0

    def counted(items: Iterable[int]) -> Iterator[int]:
        # Every origin reports, so that a long test can be cancelled.
        nonlocal done
        for item in items:
            progress(done / steps)
            done += 1
            yield item

    full = {
        model: evaluate(values, model, horizons, counted(starts), events=known) for model in models
    }
    limited = {
        (model, length): evaluate(
            values, model, horizons, counted(starts), training_days=length, events=known
        )
        for model in CANDIDATES
        for length in lengths
    }

    result = _MetricResults()
    for horizon in HORIZONS:
        compared = common({model: full[model].get(horizon, []) for model in models})
        chosen = select_model(compared, days, horizon)
        result.selections.append(
            ModelSelection(
                metric_name=metric,
                horizon_days=horizon,
                model=chosen.model,
                evidence=chosen.evidence,
                reason=chosen.reason,
            )
        )
        for model, windows in compared.items():
            result.rows.append(_row(history, metric, model, horizon, None, windows))
        usable = usable_windows(days, horizon)
        for model in CANDIDATES if usable else ():
            by_length = {length: limited[model, length][horizon] for length in usable}
            shared = set.intersection(
                *({window.origin_day for window in windows} for windows in by_length.values())
            )
            for length, windows in by_length.items():
                same = [window for window in windows if window.origin_day in shared]
                if same:
                    result.rows.append(_row(history, metric, model, horizon, length, same))
    return result


def _row(
    history: History,
    metric: str,
    model: ForecastModel,
    horizon: int,
    training_days: int | None,
    windows: Sequence[Window],
) -> dict[str, Any]:
    result = score(windows, history.days, horizon)
    if result is None:
        raise ValueError("no windows")
    return {
        "metric_name": metric,
        "model": model,
        "horizon_days": horizon,
        "training_days": training_days,
        "windows": result.windows,
        "independent": result.independent,
        "observations": result.observations,
        "mae": result.mae,
        "rmse": result.rmse,
        "mape": result.mape,
        "wape": result.wape,
        "mase": result.mase,
        "bias": result.bias,
        "coverage_80": result.coverage[80],
        "coverage_95": result.coverage[95],
        "autocorrelation": result.autocorrelation,
        "quantiles": list(result.quantiles),
        "tests": [_test(history, window, horizon) for window in windows],
    }


def _test(history: History, window: Window, horizon: int) -> dict[str, Any]:
    origin = history.first + window.origin_day * DAY
    actual = float(daily_means(window.actual)[-1])
    return {
        "origin": origin.isoformat(),
        "mae": window.mae,
        "bias": float(np.nanmean(window.errors)),
        "last_day": (origin + (horizon - 1) * DAY).isoformat(),
        "predicted": float(window.predicted[-24:].mean()),
        "actual": actual if np.isfinite(actual) else None,
    }


def _summary(run: BacktestRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "cluster_id": run.cluster.cluster_id,
        "display_name": run.cluster.display_name,
        "dataset": DatasetRef.model_validate(run.dataset),
        "data_start": run.data_start,
        "data_end": run.data_end,
        "events": run.events,
        "created_at": run.created_at,
    }


def list_backtests(
    session: Session, slug: str | None, limit: int, offset: int
) -> Page[BacktestSummary]:
    query = select(BacktestRun).options(
        selectinload(BacktestRun.cluster), selectinload(BacktestRun.dataset)
    )
    # Joined always, so clusters outside the scope of the request drop out.
    query = query.join(Cluster, Cluster.id == BacktestRun.cluster_id)
    if slug:
        query = query.where(Cluster.cluster_id == slug)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    runs = session.scalars(
        query.order_by(BacktestRun.created_at.desc(), BacktestRun.id).limit(limit).offset(offset)
    )
    items = [BacktestSummary.model_validate(_summary(run)) for run in runs]
    return Page[BacktestSummary].build(items, total, limit, offset)


def _run(session: Session, backtest_id: UUID) -> BacktestRun:
    run = session.get(BacktestRun, backtest_id)
    if run is None or run.cluster is None or not in_scope(run.cluster.cluster_id):
        raise NotFoundError("This test does not exist")
    return run


def get_backtest(session: Session, backtest_id: UUID) -> BacktestDetail:
    run = _run(session, backtest_id)
    return BacktestDetail(
        **_summary(run),
        coverage=run.coverage,
        selections=[ModelSelection.model_validate(item) for item in run.selections],
    )


def delete_backtest(session: Session, backtest_id: UUID) -> None:
    session.delete(_run(session, backtest_id))
    session.commit()


def get_scores(
    session: Session, backtest_id: UUID, metric: str, horizon_days: int
) -> BacktestScores:
    _run(session, backtest_id)
    if metric not in FORECAST_TARGETS:
        raise NotFoundError(f"This test does not contain {metric}")
    rows = session.scalars(
        select(BacktestResult)
        .where(
            BacktestResult.backtest_id == backtest_id,
            BacktestResult.metric_name == metric,
            BacktestResult.horizon_days == horizon_days,
        )
        .order_by(BacktestResult.id)
    )
    models: list[ModelScore] = []
    windows: list[ModelScore] = []
    for row in rows:
        (models if row.training_days is None else windows).append(
            ModelScore.model_validate(
                {name: getattr(row, name) for name in ModelScore.model_fields if name != "evidence"}
                | {"evidence": evidence(row.windows, row.independent)}
            )
        )
    return BacktestScores(
        metric_name=metric,
        unit=CATALOG[metric].unit,
        horizon_days=horizon_days,
        models=models,
        training_windows=windows,
    )
