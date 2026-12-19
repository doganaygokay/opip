"""Starts, calculates and reads resource recommendations. The rules are in app/analytics.

Nothing here can change a cluster: the result is a table, and text that a person may apply.
"""

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from fnmatch import fnmatchcase
from itertools import groupby
from typing import Any, Literal
from uuid import UUID

import numpy as np
from sqlalchemy import ColumnElement, Select, delete, func, insert, or_, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.analytics.forecasting.models import InsufficientDataError
from app.analytics.rightsizing.engine import (
    MIB,
    Analysis,
    Container,
    Decision,
    Flag,
    FloatArray,
    Policy,
    Reason,
    Result,
    Risk,
    analyse,
)
from app.auth.principal import current_scope, in_scope
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    Cluster,
    ClusterEnvironment,
    Dataset,
    DatasetKind,
    Job,
    JobType,
    MetricLevel,
    OptimizationRun,
    Recommendation,
)
from app.repositories import optimization as repository
from app.repositories.history import EPOCH, extent
from app.schemas.cluster import DatasetRef, Page
from app.schemas.optimization import (
    ContainerUsage,
    Issue,
    NamespaceTotals,
    OptimizationRequest,
    OptimizationSummary,
    RecommendationDetail,
    RecommendationRead,
    ResourceAdvice,
    ResourceTotals,
    RunRead,
    SortBy,
)
from app.services.clusters import get_cluster
from app.services.history import choose_bucket, csv_stream, csv_text
from app.workers.queue import JobAlreadyActiveError, enqueue

Resource = Literal["cpu", "memory"]
RESOURCES: tuple[Resource, Resource] = ("cpu", "memory")
PATCHABLE = ("Deployment", "StatefulSet", "DaemonSet")
SHOWN_NAMESPACES = 10


def start(session: Session, data: OptimizationRequest) -> Job:
    cluster = get_cluster(session, data.cluster_id)
    if extent(session, [cluster.id], MetricLevel.WORKLOAD) is None:
        raise InvalidInputError("This cluster has no workload measurements yet")
    try:
        job = enqueue(
            session,
            JobType.OPTIMIZE,
            {
                "cluster_pk": cluster.id,
                "subject": cluster.cluster_id,
                **data.model_dump(exclude={"cluster_id"}),
            },
            dedupe_key=f"optimize:{cluster.id}",
        )
    except JobAlreadyActiveError as error:
        raise ConflictError("The workloads of this cluster are already being analysed") from error
    session.commit()
    session.refresh(job)
    return job


def calculate(
    session: Session,
    job_id: UUID,
    params: Mapping[str, Any],
    progress: Callable[[float, str], None],
) -> OptimizationRun:
    """Analyse every container. Replaces the previous recommendations of this data."""
    cluster = session.get(Cluster, int(params["cluster_pk"]))
    if cluster is None or cluster.active_dataset_id is None:
        raise InvalidInputError("This cluster has no data")
    stored = extent(session, [cluster.id], MetricLevel.WORKLOAD)
    if stored is None:
        raise InvalidInputError("This cluster has no workload measurements yet")
    dataset_pk, interval = cluster.active_dataset_id, stored.interval_seconds
    size = int(
        min(timedelta(days=params["days"]), stored.end - stored.start) / timedelta(seconds=interval)
    )
    end = stored.end
    begin = end - size * timedelta(seconds=interval)
    policy = Policy(
        cpu_margin=params["cpu_margin_pct"] / 100,
        memory_margin=params["memory_margin_pct"] / 100,
        min_coverage=cluster.min_coverage_pct / 100,
    )

    total = max(repository.count_workloads(session, cluster.id, dataset_pk), 1)
    rows: list[dict[str, Any]] = []
    for index, workload in enumerate(
        repository.workloads(
            session,
            cluster_pk=cluster.id,
            dataset_pk=dataset_pk,
            start=begin,
            end=end,
            interval_seconds=interval,
        )
    ):
        progress(0.02 + 0.9 * min(index / total, 1), "Analysing workloads")
        critical = any(
            fnmatchcase(workload.namespace, pattern) for pattern in params["critical_namespaces"]
        )
        for name, metrics in workload.containers.items():
            container = _container(
                metrics, workload.replicas, size, 86_400 / interval, critical=critical
            )
            rows.append(
                {
                    "namespace": workload.namespace,
                    "workload_kind": workload.kind,
                    "workload_name": workload.name,
                    "container": name,
                    "critical": critical,
                    **_columns(analyse(container, policy), container),
                }
            )
    if not rows:
        raise InsufficientDataError("There are no workload measurements in this period")

    progress(0.95, "Saving the recommendations")

    def average(metric: str) -> float | None:
        return repository.cluster_average(session, cluster.id, dataset_pk, metric, begin, end)

    run = OptimizationRun(
        cluster_id=cluster.id,
        dataset_id=dataset_pk,
        job_id=job_id,
        period_start=begin,
        period_end=end,
        cpu_margin_pct=params["cpu_margin_pct"],
        memory_margin_pct=params["memory_margin_pct"],
        min_coverage_pct=cluster.min_coverage_pct,
        critical=params["critical_namespaces"],
        cluster_cpu_request=average("cluster_cpu_request"),
        cluster_memory_request=average("cluster_memory_request"),
    )
    session.execute(
        delete(OptimizationRun).where(
            OptimizationRun.cluster_id == cluster.id, OptimizationRun.dataset_id == dataset_pk
        )
    )
    session.add(run)
    session.flush()
    session.execute(insert(Recommendation), [row | {"run_id": run.id} for row in rows])
    session.commit()
    return run


def _container(
    metrics: Mapping[str, FloatArray],
    replicas: FloatArray | None,
    size: int,
    per_day: float,
    *,
    critical: bool,
) -> Container:
    missing = np.full(size, np.nan)

    def series(name: str) -> FloatArray:
        return metrics.get(f"container_{name}", missing)

    def newest(name: str) -> float | None:
        values = series(name)
        known = values[np.isfinite(values)]
        # Zero means that nothing is configured.
        return (float(known[-1]) or None) if len(known) else None

    return Container(
        per_day=per_day,
        cpu=series("cpu_usage"),
        cpu_busiest=series("cpu_usage_max"),
        throttled=series("cpu_throttled"),
        memory=series("memory_working_set"),
        memory_busiest=series("memory_working_set_max"),
        restarts=series("restarts"),
        oom_kills=series("oom_kills"),
        replicas=missing if replicas is None else replicas,
        cpu_request=newest("cpu_request"),
        cpu_limit=newest("cpu_limit"),
        memory_request=newest("memory_request"),
        memory_limit=newest("memory_limit"),
        critical=critical,
    )


def _columns(analysis: Analysis, container: Container) -> dict[str, Any]:
    def advice(
        prefix: Resource, result: Result, request: float | None, limit: float | None
    ) -> dict[str, Any]:
        gain = 0.0
        if result.decision in (Decision.REDUCE, Decision.INCREASE):
            gain = ((request or 0) - (result.recommended or 0)) * analysis.replicas
        return {
            f"{prefix}_request": request,
            f"{prefix}_limit": limit,
            f"{prefix}_decision": result.decision,
            f"{prefix}_reason": result.reason,
            f"{prefix}_recommended": result.recommended,
            f"{prefix}_recommended_limit": result.recommended_limit,
            f"{prefix}_risk": result.risk,
            f"{prefix}_flags": list(result.flags),
            f"{prefix}_usage": asdict(result.statistics) if result.statistics else None,
            f"{prefix}_gain": gain,
        }

    return {
        "replicas": analysis.replicas,
        "autoscaled": analysis.autoscaled,
        "days": round(analysis.days, 2),
        "coverage_pct": round(analysis.coverage * 100, 2),
        "restarts": analysis.restarts,
        "oom_kills": analysis.oom_kills,
        "throttled_mean": analysis.throttled_mean,
        "throttled_p95": analysis.throttled_p95,
        **advice("cpu", analysis.cpu, container.cpu_request, container.cpu_limit),
        **advice("memory", analysis.memory, container.memory_request, container.memory_limit),
    }


# Reading


@dataclass(frozen=True)
class Filters:
    cluster_id: str | None = None
    kind: DatasetKind | None = None
    environment: ClusterEnvironment | None = None
    namespace: str | None = None
    search: str | None = None
    # Limits decision, risk and gain to one resource. Otherwise either may match.
    resource: Resource | None = None
    decision: Decision | None = None
    risk: Risk | None = None
    min_gain: float | None = None
    min_coverage_pct: float | None = None
    issue: Issue | None = None


def _runs(session: Session, filters: Filters) -> list[OptimizationRun]:
    """The analysis of the data that each chosen cluster shows."""
    if filters.min_gain is not None and filters.resource is None:
        raise InvalidInputError("A lowest gain needs a choice of CPU or memory")
    query = (
        select(OptimizationRun)
        .join(
            Cluster,
            (Cluster.id == OptimizationRun.cluster_id)
            & (Cluster.active_dataset_id == OptimizationRun.dataset_id),
        )
        .options(contains_eager(OptimizationRun.cluster), joinedload(OptimizationRun.dataset))
        .order_by(Cluster.cluster_id)
    )
    if filters.cluster_id:
        query = query.where(Cluster.id == get_cluster(session, filters.cluster_id).id)
    elif filters.kind is None:
        raise InvalidInputError("Choose a cluster, or either real or synthetic clusters")
    if filters.kind:
        query = query.join(Dataset, Dataset.id == OptimizationRun.dataset_id).where(
            Dataset.kind == filters.kind
        )
    if filters.environment:
        query = query.where(Cluster.environment == filters.environment)
    return list(session.scalars(query).unique())


def _conditions(runs: Sequence[OptimizationRun], filters: Filters) -> list[ColumnElement[bool]]:
    row = Recommendation
    chosen: tuple[Resource, ...] = (filters.resource,) if filters.resource else RESOURCES
    result: list[ColumnElement[bool]] = [
        row.run_id.in_([run.id for run in runs]),
        current_scope.get().namespace_condition(row.namespace),
    ]
    if filters.namespace:
        result.append(row.namespace == filters.namespace)
    if filters.search:
        result.append(
            or_(
                *(
                    column.icontains(filters.search, autoescape=True)
                    for column in (row.workload_name, row.container, row.namespace)
                )
            )
        )
    # All of these must hold for the same resource.
    per_resource: list[ColumnElement[bool]] = []
    for name in chosen:
        parts: list[ColumnElement[bool]] = []
        if filters.decision:
            parts.append(getattr(row, f"{name}_decision") == filters.decision)
        if filters.risk:
            parts.append(getattr(row, f"{name}_risk") == filters.risk)
        if filters.min_gain is not None:
            parts.append(getattr(row, f"{name}_gain") >= filters.min_gain)
        if parts:
            condition = parts[0]
            for part in parts[1:]:
                condition = condition & part
            per_resource.append(condition)
    if per_resource:
        result.append(or_(*per_resource))
    if filters.min_coverage_pct is not None:
        result.append(row.coverage_pct >= filters.min_coverage_pct)
    if filters.issue is Issue.THROTTLED:
        result.append(row.cpu_flags.contains([Flag.THROTTLED]))
    elif filters.issue is Issue.OOM:
        result.append(_oom_candidate())
    elif filters.issue is Issue.NO_RECOMMENDATION:
        result.append(_without_recommendation(chosen))
    return result


def _oom_candidate() -> ColumnElement[bool]:
    """Killed already, or more memory in use than requested."""
    return or_(Recommendation.oom_kills > 0, Recommendation.memory_reason == Reason.ABOVE_REQUEST)


def _without_recommendation(resources: Sequence[Resource]) -> ColumnElement[bool]:
    return or_(
        *(getattr(Recommendation, f"{name}_decision") == Decision.NONE for name in resources)
    )


def summary(session: Session, filters: Filters) -> OptimizationSummary:
    runs = _runs(session, filters)
    row = Recommendation
    where = _conditions(runs, filters)
    workload = func.concat_ws("/", row.run_id, row.namespace, row.workload_kind, row.workload_name)
    containers, workloads, throttled, killed, without = session.execute(
        select(
            func.count(),
            func.count(func.distinct(workload)),
            func.count().filter(row.cpu_flags.contains([Flag.THROTTLED])),
            func.count().filter(_oom_candidate()),
            func.count().filter(_without_recommendation(RESOURCES)),
        ).where(*where)
    ).one()
    cpu_gain = func.sum(row.cpu_gain)
    namespaces = session.execute(
        select(
            row.run_id,
            row.namespace,
            func.count(),
            func.sum(func.coalesce(row.cpu_request, 0) * row.replicas),
            cpu_gain,
            func.sum(func.coalesce(row.memory_request, 0) * row.replicas),
            func.sum(row.memory_gain),
        )
        .where(*where)
        .group_by(row.run_id, row.namespace)
        .order_by(cpu_gain.desc(), row.namespace)
        .limit(SHOWN_NAMESPACES)
    )
    slugs = {run.id: run.cluster.cluster_id for run in runs}
    wide = current_scope.get().namespaces is None

    def whole(values: list[float | None]) -> float | None:
        known = [value for value in values if value is not None]
        return sum(known) if known and len(known) == len(values) else None

    return OptimizationSummary(
        kind=_kind(runs[0].dataset) if runs else None,
        runs=[_run_read(run) for run in runs],
        containers=containers,
        workloads=workloads,
        cpu=_totals(session, "cpu", where),
        memory=_totals(session, "memory", where),
        # Cluster totals would show what the namespaces outside a limited scope use.
        cluster_cpu_request=whole([run.cluster_cpu_request for run in runs]) if wide else None,
        cluster_memory_request=whole([run.cluster_memory_request for run in runs])
        if wide
        else None,
        throttled=throttled,
        oom_risk=killed,
        no_recommendation=without,
        namespaces=[
            NamespaceTotals(
                cluster_id=slugs[item[0]],
                namespace=item[1],
                containers=item[2],
                cpu_request=item[3],
                cpu_gain=item[4],
                memory_request=item[5],
                memory_gain=item[6],
            )
            for item in namespaces
        ],
    )


def _kind(dataset: Dataset) -> Literal["real", "synthetic"]:
    return "real" if dataset.kind == DatasetKind.REAL else "synthetic"


def _totals(
    session: Session, resource: Resource, where: Sequence[ColumnElement[bool]]
) -> ResourceTotals:
    row = Recommendation
    decision = getattr(row, f"{resource}_decision")
    risk = getattr(row, f"{resource}_risk")
    request = getattr(row, f"{resource}_request")
    totals = ResourceTotals(
        request=0,
        recommended=0,
        freed=0,
        added=0,
        freed_by_risk=dict.fromkeys(Risk, 0.0),
        by_decision=dict.fromkeys(Decision, 0),
    )
    for found, level, count, requested, gained in session.execute(
        select(
            decision,
            risk,
            func.count(),
            func.sum(func.coalesce(request, 0) * row.replicas),
            func.sum(getattr(row, f"{resource}_gain")),
        )
        .where(*where)
        .group_by(decision, risk)
    ):
        totals.by_decision[Decision(found)] += count
        totals.request += requested
        totals.recommended += requested - gained
        if found == Decision.REDUCE:
            totals.freed += gained
            totals.freed_by_risk[Risk(level)] += gained
        elif found == Decision.INCREASE:
            totals.added -= gained
    return totals


def _rows(
    runs: Sequence[OptimizationRun], filters: Filters, sort: SortBy
) -> Select[Recommendation]:
    row = Recommendation
    order: dict[SortBy, ColumnElement[Any]] = {
        SortBy.CPU_GAIN: row.cpu_gain.desc(),
        SortBy.MEMORY_GAIN: row.memory_gain.desc(),
        SortBy.CPU_SHORTAGE: row.cpu_gain.asc(),
        SortBy.MEMORY_SHORTAGE: row.memory_gain.asc(),
    }
    first = [order[sort]] if sort in order else []
    return (
        select(row)
        .where(*_conditions(runs, filters))
        .order_by(
            *first, row.namespace, row.workload_kind, row.workload_name, row.container, row.id
        )
    )


def recommendations(
    session: Session, filters: Filters, sort: SortBy, limit: int, offset: int
) -> Page[RecommendationRead]:
    runs = _runs(session, filters)
    query = _rows(runs, filters, sort)
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    slugs = {run.id: run.cluster.cluster_id for run in runs}
    items = [
        RecommendationRead(**_read(item, slugs[item.run_id]))
        for item in session.scalars(query.limit(limit).offset(offset))
    ]
    return Page[RecommendationRead].build(items, total, limit, offset)


def _get(session: Session, recommendation_id: int) -> Recommendation:
    found = session.get(Recommendation, recommendation_id)
    run = None if found is None else session.get(OptimizationRun, found.run_id)
    if (
        found is None
        or run is None
        or run.cluster is None
        or not in_scope(run.cluster.cluster_id, found.namespace)
    ):
        raise NotFoundError("This recommendation no longer exists; a newer analysis replaced it")
    return found


def get_recommendation(session: Session, recommendation_id: int) -> RecommendationDetail:
    found = _get(session, recommendation_id)
    changes = _changes([found], include_high_risk=True)
    return RecommendationDetail(
        **_read(found, found.run.cluster.cluster_id),
        run=_run_read(found.run),
        yaml="".join(_yaml(found.run, changes)) if changes else None,
    )


def delete_run(session: Session, run_id: UUID) -> None:
    run = session.get(OptimizationRun, run_id)
    if run is None:
        raise NotFoundError("This analysis does not exist")
    session.delete(run)
    session.commit()


def container_usage(session: Session, recommendation_id: int, max_points: int) -> ContainerUsage:
    found = _get(session, recommendation_id)
    run = found.run
    stored = extent(session, [run.cluster_id], MetricLevel.WORKLOAD)
    if stored is None or run.cluster.active_dataset_id != run.dataset_id:
        raise NotFoundError("The measurements of this analysis are no longer shown")
    bucket = choose_bucket(run.period_end - run.period_start, stored.interval_seconds, max_points)
    width = timedelta(seconds=bucket)
    at = EPOCH + (run.period_start - EPOCH) // width * width
    timestamps: list[datetime] = []
    while at < run.period_end:
        timestamps.append(at)
        at += width
    position = {timestamp: index for index, timestamp in enumerate(timestamps)}

    def empty() -> list[float | None]:
        return [None] * len(timestamps)

    averages = {"container_cpu_usage": empty(), "container_memory_working_set": empty()}
    highest = {"container_cpu_usage_max": empty(), "container_memory_working_set_max": empty()}
    for metric, start_of_bucket, average, maximum in repository.container_buckets(
        session,
        cluster_pk=run.cluster_id,
        dataset_pk=run.dataset_id,
        container=(found.namespace, found.workload_kind, found.workload_name, found.container),
        metrics=[*averages, *highest],
        start=run.period_start,
        end=run.period_end,
        bucket_seconds=bucket,
    ):
        index = position[start_of_bucket]
        if metric in averages:
            averages[metric][index] = average
        else:
            highest[metric][index] = maximum
    return ContainerUsage(
        bucket_seconds=bucket,
        timestamps=timestamps,
        cpu_average=averages["container_cpu_usage"],
        cpu_busiest=highest["container_cpu_usage_max"],
        memory_average=averages["container_memory_working_set"],
        memory_busiest=highest["container_memory_working_set_max"],
    )


def _run_read(run: OptimizationRun) -> RunRead:
    return RunRead(
        id=run.id,
        cluster_id=run.cluster.cluster_id,
        display_name=run.cluster.display_name,
        environment=run.cluster.environment,
        dataset=DatasetRef.model_validate(run.dataset),
        period_start=run.period_start,
        period_end=run.period_end,
        cpu_margin_pct=run.cpu_margin_pct,
        memory_margin_pct=run.memory_margin_pct,
        min_coverage_pct=run.min_coverage_pct,
        critical=run.critical,
        created_at=run.created_at,
    )


WORKLOAD_FIELDS = (
    "namespace",
    "workload_kind",
    "workload_name",
    "container",
    "replicas",
    "autoscaled",
    "critical",
    "days",
    "coverage_pct",
    "restarts",
    "oom_kills",
    "throttled_mean",
    "throttled_p95",
)


def _read(item: Recommendation, slug: str) -> dict[str, Any]:
    return {
        "id": item.id,
        "cluster_id": slug,
        **{name: getattr(item, name) for name in WORKLOAD_FIELDS},
        **{
            resource: ResourceAdvice.model_validate(
                {name: getattr(item, f"{resource}_{name}") for name in ResourceAdvice.model_fields}
            )
            for resource in RESOURCES
        },
    }


# Export


CSV_UNITS: dict[Resource, str] = {"cpu": "cores", "memory": "bytes"}
CSV_VALUES = ("request", "recommended", "limit", "recommended_limit")
CSV_STATISTICS = ("mean", "p95", "p99", "maximum")
CSV_LABELS = ("decision", "reason", "risk")


def export_csv(session: Session, filters: Filters, sort: SortBy) -> Iterator[str]:
    """Invalid filters raise before the first line is sent."""
    runs = _runs(session, filters)
    return csv_stream(_csv_rows(session, runs, _rows(runs, filters, sort)))


def _csv_rows(
    session: Session, runs: Sequence[OptimizationRun], query: Select[Recommendation]
) -> Iterator[Sequence[Any]]:
    header = ["cluster_id", "source", *WORKLOAD_FIELDS]
    for name, unit in CSV_UNITS.items():
        header += [f"{name}_{column}_{unit}" for column in CSV_VALUES]
        header += [f"{name}_usage_{column}_{unit}" for column in CSV_STATISTICS]
        header += [f"{name}_{column}" for column in (*CSV_LABELS, "flags")]
        header.append(f"{name}_gain_all_replicas_{unit}")
    yield [*header, "period_start", "period_end", "calculated_at"]
    by_id = {run.id: run for run in runs}
    for item in session.scalars(query.execution_options(yield_per=500)):
        run = by_id[item.run_id]
        line: list[Any] = [run.cluster.cluster_id, run.dataset.kind]
        for field in WORKLOAD_FIELDS:
            value = getattr(item, field)
            line.append(csv_text(value) if isinstance(value, str) else value)
        for name in CSV_UNITS:
            usage = getattr(item, f"{name}_usage") or {}
            line += [getattr(item, f"{name}_{column}") for column in CSV_VALUES]
            line += [usage.get(column) for column in CSV_STATISTICS]
            line += [getattr(item, f"{name}_{column}") for column in CSV_LABELS]
            line += [" ".join(getattr(item, f"{name}_flags")), getattr(item, f"{name}_gain")]
        times = (run.period_start, run.period_end, run.created_at)
        yield [*line, *(at.strftime("%Y-%m-%dT%H:%M:%SZ") for at in times)]


def export_yaml(session: Session, filters: Filters, *, include_high_risk: bool) -> str:
    if not filters.cluster_id:
        raise InvalidInputError("Choose one cluster: a patch belongs to one cluster")
    runs = _runs(session, filters)
    if not runs:
        raise NotFoundError("There is no analysis of this cluster yet")
    items = session.scalars(_rows(runs, filters, SortBy.NAME)).all()
    return "".join(_yaml(runs[0], _changes(items, include_high_risk=include_high_risk)))


Patch = dict[str, dict[Resource, str]]


def quantity(resource: Resource, value: float) -> str:
    return f"{round(value * 1000)}m" if resource == "cpu" else f"{round(value / MIB)}Mi"


def _changes(
    items: Sequence[Recommendation], *, include_high_risk: bool
) -> list[tuple[Recommendation, Patch]]:
    """What a patch would set. Lower limits are never part of it."""
    result = []
    for item in items:
        if item.workload_kind not in PATCHABLE:
            continue
        patch: Patch = {}
        for name in RESOURCES:
            if getattr(item, f"{name}_risk") == Risk.HIGH and not include_high_risk:
                continue
            if getattr(item, f"{name}_decision") in (Decision.REDUCE, Decision.INCREASE):
                recommended = getattr(item, f"{name}_recommended")
                patch.setdefault("requests", {})[name] = quantity(name, recommended)
            limit = getattr(item, f"{name}_limit")
            recommended_limit = getattr(item, f"{name}_recommended_limit")
            if limit and recommended_limit and recommended_limit > limit:
                patch.setdefault("limits", {})[name] = quantity(name, recommended_limit)
        if patch:
            result.append((item, patch))
    return result


def _yaml(run: OptimizationRun, changes: Sequence[tuple[Recommendation, Patch]]) -> Iterator[str]:
    """Strategic merge patches. Names come from imported files, so they are quoted."""
    yield (
        "# Suggested by OPIP and not applied. Review it and use your own deployment process.\n"
        f"# Cluster {run.cluster.cluster_id}, {run.dataset.kind} data from "
        f"{run.period_start:%Y-%m-%d %H:%M} to {run.period_end:%Y-%m-%d %H:%M} UTC, "
        f"calculated {run.created_at:%Y-%m-%d %H:%M} UTC.\n"
    )
    if not changes:
        yield "# Nothing to change.\n"

    def workload(change: tuple[Recommendation, Patch]) -> tuple[str, str, str]:
        return change[0].namespace, change[0].workload_kind, change[0].workload_name

    for (namespace, kind, name), parts in groupby(changes, key=workload):
        yield (
            "---\napiVersion: apps/v1\n"
            f"kind: {kind}\nmetadata:\n  name: {json.dumps(name)}\n"
            f"  namespace: {json.dumps(namespace)}\n"
            "spec:\n  template:\n    spec:\n      containers:\n"
        )
        for item, patch in parts:
            yield f"        - name: {json.dumps(item.container)}\n          resources:\n"
            for section, values in patch.items():
                yield f"            {section}:\n"
                for resource, value in values.items():
                    yield f"              {resource}: {value}\n"
