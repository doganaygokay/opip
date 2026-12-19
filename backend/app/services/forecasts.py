"""Starts, calculates and reads forecasts. The models are in app/analytics/forecasting."""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, selectinload

from app.analytics.forecasting.backtest import (
    Evidence,
    IntervalTest,
    Selection,
    check_interval,
    choose,
    widen,
)
from app.analytics.forecasting.capacity import Crossing as ModelCrossing
from app.analytics.forecasting.capacity import crossings, nodes_needed
from app.analytics.forecasting.events import Effect, Event, FloatArray, IntArray, Shape, ShapeKind
from app.analytics.forecasting.models import (
    MIN_INTERVAL_DAYS,
    MIN_TREND_SPAN_DAYS,
    Fit,
    Forecast,
    ForecastModel,
    InsufficientDataError,
    forecast,
)
from app.auth.principal import in_scope
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.ingestion.catalog import CATALOG, FORECAST_TARGETS, WORKERS
from app.models import (
    BusinessEvent,
    Cluster,
    DatasetKind,
    ForecastPoint,
    ForecastRun,
    ForecastSeries,
    Job,
    JobType,
)
from app.models.forecast import AUTOMATIC
from app.repositories import forecasts as repository
from app.schemas.cluster import DatasetRef, Page
from app.schemas.forecast import (
    Accuracy,
    Crossing,
    EventEffect,
    ForecastChart,
    ForecastDetail,
    ForecastRequest,
    ForecastSeriesRead,
    ForecastSummary,
    ModelReason,
    NodeRequirement,
    ResourceNeed,
    UsedEvent,
    WithoutEvents,
)
from app.services import events as event_service
from app.services.clusters import get_cluster
from app.services.history import choose_bucket
from app.services.training import DAY, HOUR, History, read_history, stored_extent
from app.workers.queue import JobAlreadyActiveError, enqueue

# Pods are placed by their requests, so usage does not decide the number of nodes.
NODE_RESOURCES = ("cluster_cpu_request", "cluster_memory_request", "cluster_pods_running")
THRESHOLDS = (70, 80, 90, 100)
RECOMMENDED_DAYS = 28
# An interval that had to be widened by more is mentioned.
NOTABLE_WIDENING = 1.1


def start(session: Session, data: ForecastRequest) -> Job:
    cluster = get_cluster(session, data.cluster_id)
    stored = stored_extent(session, cluster)
    days = (stored.end - stored.start) // DAY - data.holdout_days
    if data.training_days:
        days = min(days, data.training_days)
    needed = 1 if data.model == AUTOMATIC else ForecastModel(data.model).min_days
    if days < needed:
        raise InvalidInputError(
            f"This model needs at least {needed} days of history; there are {max(days, 0)}"
        )
    headroom = cluster.headroom_pct if data.headroom_pct is None else data.headroom_pct
    params = {
        "cluster_pk": cluster.id,
        "model": data.model,
        "horizon_days": data.horizon_days,
        "training_days": data.training_days,
        "headroom_pct": headroom,
        "holdout_days": data.holdout_days,
        "event_ids": [event.id for event in event_service.chosen(session, cluster, data.event_ids)],
    }
    digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    try:
        job = enqueue(
            session,
            JobType.FORECAST,
            params | {"subject": cluster.cluster_id},
            dedupe_key=f"forecast:{digest}",
        )
    except JobAlreadyActiveError as error:
        raise ConflictError("This forecast is already being calculated") from error
    session.commit()
    session.refresh(job)
    return job


@dataclass(frozen=True)
class _Result:
    """The forecast of one metric and everything that is stored with it."""

    model: ForecastModel
    selection: Selection | None
    forecast: Forecast
    capacity: float | None
    capacity_effects: tuple[Effect, ...]
    without_events: Forecast | None
    # How the interval did on past data, before it was widened.
    interval_test: IntervalTest | None

    def capacity_ahead(self) -> FloatArray | None:
        """Capacity of every hour, if planned events change it."""
        if not self.capacity or not self.capacity_effects:
            return None
        hours = np.arange(len(self.forecast.values))
        return _changed_capacity(self.capacity, self.capacity_effects, hours)


def _changed_capacity(capacity: float, effects: Sequence[Effect], hours: IntArray) -> FloatArray:
    """The measured capacity already contains what is in effect at the origin."""
    result = np.full(len(hours), capacity)
    for effect in effects:
        result = result + effect.at(hours) - effect.at(np.array([-1]))
    changed: FloatArray = np.maximum(result, 0)
    return changed


def calculate(
    session: Session,
    job_id: UUID,
    params: Mapping[str, Any],
    progress: Callable[[float, str], None],
) -> ForecastRun:
    """Forecast every metric and store the run. Replaces what an interrupted attempt stored."""
    cluster = session.get(Cluster, int(params["cluster_pk"]))
    if cluster is None or cluster.active_dataset is None:
        raise InvalidInputError("This cluster has no data")
    horizon, holdout = int(params["horizon_days"]), int(params["holdout_days"])
    progress(0.05, "Reading measurements")
    history = read_history(
        session, cluster, training_days=params["training_days"], holdout_days=holdout
    )
    origin = history.origin
    registered = event_service.chosen(session, cluster, params["event_ids"])

    results: dict[str, _Result] = {}
    problems: dict[str, str] = {}
    for index, metric in enumerate(FORECAST_TARGETS):
        progress(0.1 + 0.8 * index / len(FORECAST_TARGETS), f"Calculating {metric}")
        if metric not in history.hourly:
            problems[metric] = "There are no measurements in this period"
            continue
        try:
            results[metric] = _forecast_metric(
                history, metric, params["model"], horizon, registered
            )
        except InsufficientDataError as error:
            problems[metric] = str(error)
    if not results:
        raise InsufficientDataError(next(iter(problems.values())))

    progress(0.9, "Saving the forecast")
    headroom = int(params["headroom_pct"])
    run = ForecastRun(
        cluster_id=cluster.id,
        dataset_id=cluster.active_dataset.id,
        job_id=job_id,
        model=params["model"],
        horizon_days=horizon,
        headroom_pct=headroom,
        training_start=history.first,
        origin=origin,
        events=[_used(event).model_dump(mode="json") for event in registered],
        nodes=_nodes(results, history, horizon, headroom),
        warnings=[
            *_run_warnings(cluster, origin, history.days, horizon, holdout),
            *(f"No forecast of {metric}. {reason}." for metric, reason in problems.items()),
        ],
    )
    warning_pct = _warning_thresholds(cluster)
    for metric, result in results.items():
        run.series.append(
            _series(
                metric,
                result,
                history,
                sorted({*THRESHOLDS, warning_pct[metric]}),
                horizon,
                cluster.min_coverage_pct,
            )
        )
    session.execute(delete(ForecastRun).where(ForecastRun.job_id == job_id))
    session.add(run)
    session.flush()
    for series in run.series:
        session.execute(
            insert(ForecastPoint), _points(series.id, results[series.metric_name], origin)
        )
    session.commit()
    return run


def _forecast_metric(
    history: History,
    metric: str,
    requested: str,
    horizon: int,
    registered: Sequence[BusinessEvent],
) -> _Result:
    values = history.hourly[metric]
    demand_events = event_service.model_events(registered, metric, history.origin)
    selection = None
    if requested == AUTOMATIC:
        selection = choose(values, horizon, demand_events)
        model, result = _forecast_chosen(values, selection.model, horizon, demand_events)
        if model is not selection.model:
            selection = Selection(
                model,
                Evidence.NONE,
                "The history is too short to test models, and for any model with growth.",
            )
    else:
        model = ForecastModel(requested)
        result = forecast(values, model, horizon, demand_events)

    interval_test = None
    if result.interval_days >= horizon:
        interval_test = check_interval(values, model, horizon, demand_events)
        if interval_test:
            result = widen(result, interval_test.factors)

    capacity = history.latest(FORECAST_TARGETS[metric])
    workers = history.latest(WORKERS)
    capacity_effects: tuple[Effect, ...] = ()
    if capacity and workers:
        hours = np.arange(-1, horizon * 24)
        capacity_effects = tuple(
            Effect(event, (event.amount or 0) * capacity / round(workers), estimated=False)
            for event in event_service.capacity_events(registered, history.origin)
            if np.ptp(event.shape.at(hours)) > 0
        )
    changed = result.fit.effects or capacity_effects
    return _Result(
        model,
        selection,
        result,
        capacity,
        capacity_effects,
        forecast(values, model, horizon) if changed else None,
        interval_test,
    )


def _forecast_chosen(
    values: FloatArray, chosen: ForecastModel, horizon: int, demand_events: tuple[Event, ...]
) -> tuple[ForecastModel, Forecast]:
    """The chosen model, or a simpler one if it needs more history than there is."""
    for model in (chosen, ForecastModel.SEASONAL_NAIVE):
        try:
            return model, forecast(values, model, horizon, demand_events)
        except InsufficientDataError:
            continue
    return ForecastModel.NAIVE, forecast(values, ForecastModel.NAIVE, horizon, demand_events)


def _used(event: BusinessEvent) -> UsedEvent:
    return UsedEvent.model_validate({name: getattr(event, name) for name in UsedEvent.model_fields})


def _warning_thresholds(cluster: Cluster) -> dict[str, int]:
    return {
        "cluster_cpu_request": cluster.cpu_warning_pct,
        "cluster_cpu_usage": cluster.cpu_warning_pct,
        "cluster_memory_request": cluster.memory_warning_pct,
        "cluster_memory_working_set": cluster.memory_warning_pct,
        "cluster_pods_running": cluster.pod_warning_pct,
    }


def _run_warnings(
    cluster: Cluster, origin: datetime, days: int, horizon: int, holdout: int
) -> list[str]:
    result = []
    if days < RECOMMENDED_DAYS:
        result.append(
            f"Only {days} days of history. Growth and weekly patterns are uncertain; "
            f"{RECOMMENDED_DAYS} days or more are better."
        )
    if days < MIN_TREND_SPAN_DAYS + horizon:
        result.append(
            f"{days} days of history are too short to test a forecast {horizon} days ahead. "
            "Treat it as unvalidated."
        )
    age = datetime.now(UTC) - origin - holdout * DAY
    if (
        cluster.active_dataset
        and cluster.active_dataset.kind == DatasetKind.REAL
        and age > timedelta(days=1)
    ):
        result.append(f"The newest data was {age.days} days old when this was calculated.")
    return result


def _series(
    metric: str,
    result: _Result,
    history: History,
    thresholds: list[int],
    horizon: int,
    min_coverage_pct: int,
) -> ForecastSeries:
    made, capacity = result.forecast, result.capacity
    fit = made.fit
    coverage = float(np.isfinite(history.hourly[metric]).mean()) * 100
    warnings = []
    if coverage < min_coverage_pct:
        warnings.append(f"Only {coverage:.0f}% of the hours were measured.")
    if made.interval_days == 0:
        warnings.append(
            f"No prediction interval: the history holds fewer than {MIN_INTERVAL_DAYS} "
            "comparable days."
        )
    elif made.interval_days < horizon:
        warnings.append(
            f"The prediction interval ends after {made.interval_days} days: the history holds "
            "too few past forecasts that look further ahead."
        )
    test = result.interval_test
    if test and test.factors[80] >= NOTABLE_WIDENING:
        warnings.append(
            f"In {test.tests} tests on past data the 80% interval contained only "
            f"{test.inside:.0f}% of the measurements, so it was made {test.factors[80]:.1f} times "
            "as wide."
        )
    if made.slope_interval and made.slope_interval[0] <= 0 <= made.slope_interval[1]:
        warnings.append("The growth cannot be told apart from zero.")
    if not capacity:
        warnings.append("Capacity was not measured, so no threshold can be calculated.")
    warnings += made.notes
    low, high = made.slope_interval or (None, None)

    def all_crossings(of: Forecast, ahead: FloatArray | None) -> list[dict[str, Any]]:
        if not capacity:
            return []
        return [_crossing(of, capacity, ahead, pct, history.origin) for pct in thresholds]

    plain = result.without_events
    return ForecastSeries(
        metric_name=metric,
        model=result.model,
        selection=ModelReason(
            evidence=result.selection.evidence, reason=result.selection.reason
        ).model_dump(mode="json")
        if result.selection
        else None,
        current=history.latest(metric),
        capacity=capacity,
        level=fit.level,
        growth_per_day=fit.growth,
        slope=fit.slope,
        growth_low=low,
        growth_high=high,
        pattern=fit.pattern.tolist(),
        effects=[_store(effect) for effect in fit.effects],
        capacity_effects=[_store(effect) for effect in result.capacity_effects],
        without_events=WithoutEvents(
            level=plain.fit.level,
            peak=float(plain.values.max()),
            growth_per_day=plain.fit.growth,
            crossings=[Crossing.model_validate(item) for item in all_crossings(plain, None)],
        ).model_dump(mode="json")
        if plain
        else None,
        coverage_pct=round(coverage, 2),
        interval_days=made.interval_days,
        crossings=all_crossings(made, result.capacity_ahead()),
        warnings=warnings,
    )


def _store(effect: Effect) -> dict[str, Any]:
    shape = effect.event.shape
    return {
        "event_id": effect.event.id,
        "name": effect.event.name,
        "shape": shape.kind,
        "start": shape.start,
        "end": shape.end,
        "repeat_days": shape.repeat_days,
        "amount": effect.amount,
        "estimated": effect.estimated,
        "low": effect.low,
        "high": effect.high,
    }


def _restore(stored: Sequence[Mapping[str, Any]]) -> tuple[Effect, ...]:
    return tuple(
        Effect(
            Event(
                item["event_id"],
                item["name"],
                Shape(ShapeKind(item["shape"]), item["start"], item["end"], item["repeat_days"]),
                None,
            ),
            item["amount"],
            item["estimated"],
            item["low"],
            item["high"],
        )
        for item in stored
    )


def _crossing(
    result: Forecast,
    capacity: float,
    ahead: FloatArray | None,
    threshold_pct: int,
    origin: datetime,
) -> dict[str, Any]:
    share = threshold_pct / 100
    found = crossings(result, capacity * share, None if ahead is None else ahead * share)

    def moment(crossing: ModelCrossing) -> datetime | None:
        return None if crossing.hour is None else origin + crossing.hour * HOUR

    return Crossing(
        threshold_pct=threshold_pct,
        peak=found.peak.status,
        peak_at=moment(found.peak),
        average=found.average.status,
        average_at=moment(found.average),
        earliest_at=None if found.earliest_hour is None else origin + found.earliest_hour * HOUR,
    ).model_dump(mode="json")


def _nodes(
    results: Mapping[str, _Result],
    history: History,
    horizon: int,
    headroom_pct: int,
) -> dict[str, Any] | None:
    """Null unless every resource is known: leaving one out could hide the scarcest."""
    workers = history.latest(WORKERS)
    per_node = {}
    for metric in NODE_RESOURCES:
        result = results.get(metric)
        if result is None or not result.capacity or not workers:
            return None
        per_node[metric] = result.capacity / round(workers)
        effects = result.capacity_effects
    demand = {metric: float(results[metric].forecast.values.max()) for metric in NODE_RESOURCES}
    expected = nodes_needed(demand, per_node, headroom_pct)
    upper = None
    if all(results[metric].forecast.interval_days >= horizon for metric in NODE_RESOURCES):
        upper = nodes_needed(
            {metric: float(results[metric].forecast.upper[80].max()) for metric in NODE_RESOURCES},
            per_node,
            headroom_pct,
        )
    current = round(workers or 0)
    # The effects are the same nodes for every resource, so the last one counts them.
    last = np.array([horizon * 24 - 1])
    planned = round(
        float((_changed_capacity(current * per_node[metric], effects, last)[0]) / per_node[metric])
        - current
    )
    required = max(need.nodes for need in expected.values())
    usable = 1 - headroom_pct / 100
    return NodeRequirement(
        current=current,
        planned=planned,
        required=required,
        required_upper=max(need.nodes for need in upper.values()) if upper else None,
        additional=max(0, required - current - planned),
        resources=[
            ResourceNeed(
                metric=metric,
                demand=need.demand,
                demand_upper=upper[metric].demand if upper else None,
                per_node=need.per_node,
                nodes=need.nodes,
                nodes_upper=upper[metric].nodes if upper else None,
                additional_capacity=max(
                    0.0, need.demand / usable - need.per_node * (current + planned)
                ),
            )
            for metric, need in expected.items()
        ],
    ).model_dump(mode="json")


def _points(series_pk: int, stored: _Result, origin: datetime) -> list[dict[str, Any]]:
    def column(values: FloatArray) -> list[float | None]:
        return [value if value == value else None for value in values.tolist()]  # NaN to null

    result, plain = stored.forecast, stored.without_events
    nothing = np.full(len(result.values), np.nan)
    columns = {
        "value": column(result.values),
        "without_events": column(plain.values if plain else nothing),
        "lower_80": column(result.lower[80]),
        "upper_80": column(result.upper[80]),
        "lower_95": column(result.lower[95]),
        "upper_95": column(result.upper[95]),
    }
    return [
        {"series_id": series_pk, "timestamp": origin + hour * HOUR}
        | {name: values[hour] for name, values in columns.items()}
        for hour in range(len(result.values))
    ]


def _summary(run: ForecastRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "cluster_id": run.cluster.cluster_id,
        "display_name": run.cluster.display_name,
        "dataset": DatasetRef.model_validate(run.dataset),
        "model": run.model,
        "horizon_days": run.horizon_days,
        "headroom_pct": run.headroom_pct,
        "training_start": run.training_start,
        "origin": run.origin,
        "created_at": run.created_at,
        "warnings": run.warnings,
    }


def list_forecasts(
    session: Session, slug: str | None, limit: int, offset: int
) -> Page[ForecastSummary]:
    query = select(ForecastRun).options(
        selectinload(ForecastRun.cluster), selectinload(ForecastRun.dataset)
    )
    # Joined always, so clusters outside the scope of the request drop out.
    query = query.join(Cluster, Cluster.id == ForecastRun.cluster_id)
    if slug:
        query = query.where(Cluster.cluster_id == slug)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    runs = session.scalars(
        query.order_by(ForecastRun.created_at.desc(), ForecastRun.id).limit(limit).offset(offset)
    )
    items = [ForecastSummary.model_validate(_summary(run)) for run in runs]
    return Page[ForecastSummary].build(items, total, limit, offset)


def _run(session: Session, forecast_id: UUID) -> ForecastRun:
    run = session.get(ForecastRun, forecast_id)
    if run is None or run.cluster is None or not in_scope(run.cluster.cluster_id):
        raise NotFoundError("This forecast does not exist")
    return run


def get_forecast(session: Session, forecast_id: UUID) -> ForecastDetail:
    run = _run(session, forecast_id)
    peaks = repository.peaks(session, [series.id for series in run.series])
    measured = _measured_since(session, run)
    last = np.array([run.horizon_days * 24 - 1])
    result = []
    for series in run.series:
        fit = _fit(series)
        result.append(
            ForecastSeriesRead(
                metric_name=series.metric_name,
                unit=CATALOG[series.metric_name].unit,
                model=ForecastModel(series.model),
                selection=ModelReason.model_validate(series.selection)
                if series.selection
                else None,
                current=series.current,
                capacity=series.capacity,
                level=fit.present_level,
                level_at_end=max(float(fit.trend(last)[0]), 0),
                peak=peaks[series.id],
                growth_per_day=series.growth_per_day,
                growth_low=series.growth_low,
                growth_high=series.growth_high,
                effects=[EventEffect.model_validate(item) for item in series.effects],
                without_events=WithoutEvents.model_validate(series.without_events)
                if series.without_events
                else None,
                accuracy=_accuracy(session, series, measured.get(series.metric_name, {})),
                coverage_pct=series.coverage_pct,
                interval_days=series.interval_days,
                crossings=[Crossing.model_validate(item) for item in series.crossings],
                warnings=series.warnings,
            )
        )
    return ForecastDetail(
        **_summary(run),
        nodes=NodeRequirement.model_validate(run.nodes) if run.nodes else None,
        events=[UsedEvent.model_validate(event) for event in run.events],
        series=result,
    )


def _fit(series: ForecastSeries) -> Fit:
    return Fit(series.level, series.slope, np.array(series.pattern), _restore(series.effects))


def _measured_since(session: Session, run: ForecastRun) -> dict[str, dict[datetime, float]]:
    """Hourly averages after the origin, by metric."""
    end = run.origin + run.horizon_days * DAY
    result: dict[str, dict[datetime, float]] = {}
    for name, at, value in repository.cluster_averages(
        session,
        cluster_pk=run.cluster_id,
        dataset_pk=run.dataset_id,
        metrics=[series.metric_name for series in run.series],
        start=run.origin,
        end=end,
        bucket_seconds=3600,
    ):
        result.setdefault(name, {})[at] = value
    newest = max((max(values) for values in result.values()), default=None)
    if newest and newest < end - HOUR:
        # The newest hour may still be incomplete.
        for values in result.values():
            values.pop(newest, None)
    return result


def _accuracy(
    session: Session, series: ForecastSeries, measured: Mapping[datetime, float]
) -> Accuracy | None:
    if not measured:
        return None
    points = [
        point for point in repository.points(session, series.id) if point.timestamp in measured
    ]
    actual = np.array([measured[point.timestamp] for point in points])
    errors = np.array([point.value for point in points]) - actual

    def covered(lower: list[float | None], upper: list[float | None]) -> float | None:
        if None in lower:
            return None
        inside = (actual >= np.array(lower, float)) & (actual <= np.array(upper, float))
        return float(inside.mean()) * 100

    return Accuracy(
        hours=len(points),
        until=points[-1].timestamp + HOUR,
        mae=float(np.abs(errors).mean()),
        wape=float(np.abs(errors).sum() / np.abs(actual).sum()) * 100 if actual.any() else None,
        bias=float(errors.mean()),
        coverage_80=covered([p.lower_80 for p in points], [p.upper_80 for p in points]),
        coverage_95=covered([p.lower_95 for p in points], [p.upper_95 for p in points]),
    )


def delete_forecast(session: Session, forecast_id: UUID) -> None:
    session.delete(_run(session, forecast_id))
    session.commit()


def chart(
    session: Session, forecast_id: UUID, metric: str, history_days: int | None, max_points: int
) -> ForecastChart:
    run = _run(session, forecast_id)
    series = next((item for item in run.series if item.metric_name == metric), None)
    if series is None:
        raise NotFoundError(f"This forecast does not contain {metric}")
    shown_from = run.training_start
    if history_days:
        shown_from = max(shown_from, run.origin - timedelta(days=history_days))
    end = run.origin + timedelta(days=run.horizon_days)
    bucket = choose_bucket(end - shown_from, 3600, max_points)

    first = int(shown_from.timestamp()) // bucket
    count = -(-int(end.timestamp()) // bucket) - first
    capacity_metric = FORECAST_TARGETS[metric]
    measured: dict[str, list[float | None]] = {
        name: [None] * count for name in (metric, capacity_metric)
    }
    for name, at, value in repository.cluster_averages(
        session,
        cluster_pk=run.cluster_id,
        dataset_pk=run.dataset_id,
        metrics=list(measured),
        start=shown_from,
        end=end,
        bucket_seconds=bucket,
    ):
        measured[name][int(at.timestamp()) // bucket - first] = value

    def reduced(start: datetime, values: list[float | None]) -> list[float | None]:
        """Hourly values from a start to the average of every bucket."""
        numbers = np.array([np.nan if value is None else value for value in values], float)
        known = np.isfinite(numbers)
        seconds = int(start.timestamp()) + 3600 * np.arange(len(numbers))
        position = seconds // bucket - first
        total = np.bincount(position[known], numbers[known], minlength=count)
        amount = np.bincount(position[known], minlength=count)
        return [
            float(part / hours) if hours else None
            for part, hours in zip(total, amount, strict=True)
        ]

    points = repository.points(session, series.id)
    fitted: list[float | None] = [None] * count
    if ForecastModel(series.model).has_trend:
        hours = np.arange(-((run.origin - shown_from) // HOUR), 0)
        fitted = reduced(shown_from, _fit(series).values(hours).tolist())
    # The last known capacity is assumed to stay, apart from planned events.
    assumed: list[float | None] = [None] * count
    if series.capacity:
        effects = _restore(series.capacity_effects)
        ahead = np.arange(run.horizon_days * 24)
        assumed = reduced(run.origin, _changed_capacity(series.capacity, effects, ahead).tolist())
    capacity = [
        expected if value is None else value
        for value, expected in zip(measured[capacity_metric], assumed, strict=True)
    ]
    return ForecastChart(
        metric_name=metric,
        unit=CATALOG[metric].unit,
        origin=run.origin,
        bucket_seconds=bucket,
        timestamps=[
            datetime.fromtimestamp((first + index) * bucket, UTC) for index in range(count)
        ],
        observed=measured[metric],
        capacity=capacity,
        fitted=fitted,
        forecast=reduced(run.origin, [point.value for point in points]),
        without_events=reduced(run.origin, [point.without_events for point in points]),
        lower_80=reduced(run.origin, [point.lower_80 for point in points]),
        upper_80=reduced(run.origin, [point.upper_80 for point in points]),
        lower_95=reduced(run.origin, [point.lower_95 for point in points]),
        upper_95=reduced(run.origin, [point.upper_95 for point in points]),
    )
