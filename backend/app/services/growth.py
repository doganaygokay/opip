"""Application groups from the workload history, and growth scenarios against the newest measured
capacity (ADR 015). Stored forecasts are read by the interface, never changed here."""

from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from math import ceil
from typing import Any, get_args

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.growth import consumption, grouping, projection
from app.auth.principal import current_scope
from app.core.errors import InvalidInputError, NotFoundError
from app.models import AppGroupMapping, Cluster, MetricLevel, NamespaceHour
from app.repositories import growth as repository
from app.repositories import history as history_repository
from app.schemas.cluster import DatasetRef
from app.schemas.growth import (
    BusinessCount,
    CaseResult,
    ConflictRead,
    CrossingRead,
    EnvironmentRead,
    FitRead,
    GroupMetric,
    GroupRead,
    GroupView,
    HorizonRead,
    MappingWrite,
    Opening,
    PlanningRead,
    Resource,
    ResourceResult,
    ScenarioRequest,
    ScenarioResult,
    Statistics,
    TypicalGroup,
)
from app.services import observations
from app.services.access import audit
from app.services.clusters import get_cluster
from app.services.history import csv_stream

DAYS_PER_MONTH = 365.25 / 12
BUCKET_SECONDS = 3600
GROUP_METRICS: dict[GroupMetric, str] = {
    "cpu_request": "container_cpu_request",
    "cpu_usage": "container_cpu_usage",
    "cpu_limit": "container_cpu_limit",
    "memory_request": "container_memory_request",
    "memory_working_set": "container_memory_working_set",
    "memory_limit": "container_memory_limit",
    "pods": repository.REPLICAS,
}
# Resource to demand, capacity and unit, from the cluster totals.
RESOURCES: dict[Resource, tuple[str, str, str]] = {
    "cpu_request": ("cluster_cpu_request", "cluster_cpu_allocatable", "cores"),
    "memory_request": ("cluster_memory_request", "cluster_memory_allocatable", "bytes"),
    "pods": ("cluster_pods_running", "cluster_pods_max", "count"),
    "cpu_usage": ("cluster_cpu_usage", "cluster_cpu_allocatable", "cores"),
    "memory_working_set": ("cluster_memory_working_set", "cluster_memory_allocatable", "bytes"),
}
USAGE: frozenset[Resource] = frozenset({"cpu_usage", "memory_working_set"})
ALARMS = (70, 80, 90, 100)
HORIZONS = (7, 14, 30, 60, 90, 180, 365)
# Openings start to count one day after the first measurement: what was there is not new.
CENSORED = timedelta(days=1)


def _bucket_of(moment: datetime, bucket_seconds: int) -> datetime:
    """Start of the bucket of a moment, counted from the epoch like date_bin."""
    size = timedelta(seconds=bucket_seconds)
    return history_repository.EPOCH + (moment - history_repository.EPOCH) // size * size


def _dataset(cluster: Cluster) -> DatasetRef | None:
    return DatasetRef.model_validate(cluster.active_dataset) if cluster.active_dataset else None


def _mappings(session: Session, cluster: Cluster) -> list[AppGroupMapping]:
    return list(
        session.scalars(
            select(AppGroupMapping)
            .where(AppGroupMapping.cluster_id == cluster.id)
            .order_by(AppGroupMapping.namespace)
        )
    )


def _grouping(
    session: Session, cluster: Cluster
) -> tuple[grouping.Grouping, dict[str, repository.Seen]]:
    visible = current_scope.get().namespace_condition(NamespaceHour.namespace)
    if cluster.active_dataset_id is None:
        return grouping.classify([]), {}
    seen = {
        item.namespace: item
        for item in repository.namespaces_seen(
            session, cluster_pk=cluster.id, dataset_pk=cluster.active_dataset_id, visible=visible
        )
    }
    manual = [
        grouping.ManualMapping(item.namespace, item.group_name, item.environment)
        for item in _mappings(session, cluster)
        if item.namespace in seen
    ]
    return grouping.classify(seen, manual), seen


def _statistics(summary: consumption.Summary) -> Statistics:
    return Statistics(
        mean=summary.mean,
        median=summary.median,
        p90=summary.p90,
        p95=summary.p95,
        maximum=summary.maximum,
        samples=summary.samples,
        coverage=summary.coverage,
    )


def _openings(
    found: grouping.Grouping, seen: dict[str, repository.Seen], counted_from: datetime
) -> list[Opening]:
    result: list[Opening] = []
    for name, environments in found.groups.items():
        firsts = sorted((seen[namespace].first, env) for env, namespace in environments.items())
        for index, (at, environment) in enumerate(firsts):
            if at >= counted_from:
                kind = "opened" if index == 0 else "expanded"
                result.append(Opening(group=name, environment=environment, kind=kind, at=at))
    return sorted(result, key=lambda item: (item.at, item.group))


def _business(session: Session, cluster: Cluster, own: grouping.Grouping) -> BusinessCount | None:
    """Clusters of one group (an active-active pair) are a verified pairing; others never merge."""
    if cluster.group_id is None:
        return None
    members = list(
        session.scalars(
            select(Cluster).where(Cluster.group_id == cluster.group_id).order_by(Cluster.cluster_id)
        )
    )
    if len(members) < 2:
        return None
    groupings = {
        member.cluster_id: own if member.id == cluster.id else _grouping(session, member)[0]
        for member in members
    }
    pairs = dict.fromkeys(groupings, f"group:{cluster.group_id}")
    return BusinessCount(clusters=list(groupings), groups=grouping.business_count(groupings, pairs))


def groups(session: Session, slug: str, *, days: int, environment: str | None = None) -> GroupView:
    cluster = get_cluster(session, slug)
    scope = current_scope.get()
    found, seen = _grouping(session, cluster)
    stored = history_repository.extent(session, [cluster.id], MetricLevel.WORKLOAD)
    empty = GroupView(
        cluster_id=cluster.cluster_id,
        display_name=cluster.display_name,
        dataset=_dataset(cluster),
        partial=scope.namespaces is not None,
        period_start=None,
        period_end=None,
        bucket_seconds=BUCKET_SECONDS,
        environment=environment,
        groups=[],
        typical={},
        environments_per_group=None,
        unmatched=list(found.unmatched),
        system=list(found.system),
        conflicts=[
            ConflictRead(
                group=item.group, environment=item.environment, namespaces=list(item.namespaces)
            )
            for item in found.conflicts
        ],
        observed_since=None,
        openings_counted_from=None,
        openings=[],
        business=None,
        pending_before=None,
    )
    if cluster.active_dataset_id is None:
        return empty
    pending = repository.pending_before(session, cluster.active_dataset_id)
    empty = empty.model_copy(update={"pending_before": pending})
    if stored is None or not seen:
        return empty

    # Whole hours: the stored totals are hourly. The period ends with the bucket of the newest
    # measurement and starts at the bucket of its first day, or where the summarised hours start.
    bucket = ceil(max(BUCKET_SECONDS, stored.interval_seconds) / BUCKET_SECONDS) * BUCKET_SECONDS
    end = _bucket_of(stored.end - timedelta(seconds=stored.interval_seconds), bucket) + timedelta(
        seconds=bucket
    )
    start = _bucket_of(max(stored.start, end - timedelta(days=days)), bucket)
    if pending is not None and pending > start:
        start = _bucket_of(pending - timedelta(microseconds=1), bucket) + timedelta(seconds=bucket)
    if start >= end:
        return empty
    expected = max(1, ceil((end - start).total_seconds() / bucket))
    visible = scope.namespace_condition(NamespaceHour.namespace)
    chosen = {
        name: {
            env: namespace
            for env, namespace in environments.items()
            if environment is None or env == environment
        }
        for name, environments in found.groups.items()
    }
    chosen = {name: environments for name, environments in chosen.items() if environments}

    statistics: dict[str, dict[GroupMetric, Statistics]] = {name: {} for name in chosen}
    typical: dict[GroupMetric, TypicalGroup] = {}
    computed = {
        (row.group, row.metric): row
        for row in repository.group_statistics(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,
            members={
                namespace: name
                for name, environments in chosen.items()
                for namespace in environments.values()
            },
            metrics=GROUP_METRICS.values(),
            start=start,
            end=end,
            bucket_seconds=bucket,
            visible=visible,
        )
    }
    for key, metric in GROUP_METRICS.items():
        summaries = []
        for name in chosen:
            found_row = computed.get((name, metric))
            summary = (
                consumption.Summary(
                    mean=found_row.mean,
                    median=found_row.median,
                    p90=found_row.p90,
                    p95=found_row.p95,
                    maximum=found_row.maximum,
                    samples=found_row.samples,
                    coverage=min(1.0, found_row.samples / expected),
                )
                if found_row
                else consumption.summarise({}, expected)
            )
            summaries.append(summary)
            statistics[name][key] = _statistics(summary)
        result = consumption.typical(summaries)
        typical[key] = TypicalGroup(
            mean=result.mean,
            median=result.median,
            groups=result.groups,
            measured_empty=result.measured_empty,
            without_data=result.without_data,
        )

    observed_since = min(item.first for item in seen.values())
    counted_from = observed_since + CENSORED
    group_reads = [
        GroupRead(
            name=name,
            environments=[
                EnvironmentRead(
                    environment=env,
                    namespace=namespace,
                    source=found.source_of[namespace],
                    first_observed=seen[namespace].first,
                    last_observed=seen[namespace].last,
                )
                for env, namespace in environments.items()
            ],
            first_observed=min(seen[namespace].first for namespace in environments.values()),
            consumption=statistics[name],
        )
        for name, environments in chosen.items()
    ]
    counts = [len(environments) for environments in found.groups.values()]
    return empty.model_copy(
        update={
            "period_start": start,
            "period_end": end,
            "bucket_seconds": bucket,
            "groups": group_reads,
            "typical": typical,
            "environments_per_group": sum(counts) / len(counts) if counts else None,
            "observed_since": observed_since,
            "openings_counted_from": counted_from,
            "openings": _openings(found, seen, counted_from),
            "business": _business(session, cluster, found),
        }
    )


def export_csv(session: Session, slug: str, *, days: int) -> Iterator[str]:
    view = groups(session, slug, days=days)
    header = [
        "cluster_id",
        "group",
        "environments",
        "metric",
        "mean",
        "median",
        "p90",
        "p95",
        "maximum",
        "samples",
        "coverage",
    ]

    def rows() -> Iterator[Sequence[Any]]:
        yield header
        for group in view.groups:
            environments = " ".join(item.namespace for item in group.environments)
            for metric, stats in group.consumption.items():
                yield [
                    view.cluster_id,
                    group.name,
                    environments,
                    metric,
                    stats.mean,
                    stats.median,
                    stats.p90,
                    stats.p95,
                    stats.maximum,
                    stats.samples,
                    round(stats.coverage, 4),
                ]

    return csv_stream(rows())


# --- Manual mappings --------------------------------------------------------------------------


def list_mappings(session: Session, slug: str) -> list[AppGroupMapping]:
    return _mappings(session, get_cluster(session, slug))


def save_mapping(session: Session, by: str, slug: str, data: MappingWrite) -> AppGroupMapping:
    cluster = get_cluster(session, slug)
    mapping = session.scalars(
        select(AppGroupMapping).where(
            AppGroupMapping.cluster_id == cluster.id, AppGroupMapping.namespace == data.namespace
        )
    ).first()
    if mapping is None:
        mapping = AppGroupMapping(cluster_id=cluster.id, namespace=data.namespace)
        session.add(mapping)
    mapping.group_name = data.group_name
    mapping.environment = data.environment
    mapping.changed_by = by
    audit(session, by, "group_mapping_saved", cluster=slug, namespace=data.namespace)
    session.commit()
    session.refresh(mapping)
    return mapping


def delete_mapping(session: Session, by: str, slug: str, namespace: str) -> None:
    cluster = get_cluster(session, slug)
    mapping = session.scalars(
        select(AppGroupMapping).where(
            AppGroupMapping.cluster_id == cluster.id, AppGroupMapping.namespace == namespace
        )
    ).first()
    if mapping is None:
        raise NotFoundError(f"Namespace {namespace} has no mapping")
    audit(session, by, "group_mapping_deleted", cluster=slug, namespace=namespace)
    session.delete(mapping)
    session.commit()


# --- Scenarios --------------------------------------------------------------------------------


def _crossing(pct: float, found: projection.Crossing, origin: datetime) -> CrossingRead:
    return CrossingRead(
        pct=pct,
        status=found.status.value,
        day=found.day,
        at=None if found.day is None else origin + timedelta(days=found.day),
    )


def _growth(
    data: ScenarioRequest, case_index: int, resource: Resource, per_group: float
) -> projection.Growth:
    case = data.cases[case_index]
    expansion = 0.0
    if case.new_environments_per_month:
        if data.environments_per_group is None:
            raise InvalidInputError("New environments need the number of environments per group")
        expansion = (
            case.new_environments_per_month
            / DAYS_PER_MONTH
            * per_group
            / data.environments_per_group
        )
    return projection.Growth(
        new_per_day=case.new_groups_per_month / DAYS_PER_MONTH,
        per_group=per_group,
        closed_per_day=case.closed_groups_per_month / DAYS_PER_MONTH,
        expansion_per_day=expansion,
        events=tuple((item.day, item.change) for item in data.changes if item.resource == resource),
    )


def scenario(session: Session, slug: str, data: ScenarioRequest) -> ScenarioResult:
    cluster = get_cluster(session, slug)
    if len({case.name for case in data.cases}) != len(data.cases):
        raise InvalidInputError("Every scenario case needs its own name")
    summary = observations.summaries(session, slug)[0]
    origin = summary.timestamp
    share = min(data.threshold_pct / 100, 1 - data.reserve_pct / 100)
    resources: list[ResourceResult] = []
    first: dict[str, str | None] = {case.name: None for case in data.cases}
    first_day: dict[str, int | None] = {case.name: None for case in data.cases}
    fits: list[projection.Resource] = []
    for resource, (demand_metric, capacity_metric, unit) in RESOURCES.items():
        present = summary.values.get(demand_metric)
        capacity = summary.values.get(capacity_metric)
        per_group = data.per_group.get(resource)
        cases: list[CaseResult] = []
        if resource not in USAGE and present is not None and capacity is not None:
            fits.append(projection.Resource(resource, present, capacity, per_group))
        if present is not None and capacity is not None and per_group is not None and origin:
            for index, case in enumerate(data.cases):
                growth = _growth(data, index, resource, per_group)
                path = projection.demand_path(present, growth, data.horizon_days)
                planned = projection.first_crossing(path, capacity, share)
                request_day = projection.request_by(planned, data.lead_days)
                if (
                    resource not in USAGE
                    and planned.day is not None
                    and (first_day[case.name] is None or planned.day < first_day[case.name])  # type: ignore[operator]
                ):
                    first_day[case.name], first[case.name] = planned.day, resource
                cases.append(
                    CaseResult(
                        name=case.name,
                        change_per_day=float(path[1] - path[0]) if len(path) > 1 else 0.0,
                        path=[float(value) for value in path],
                        crossings=[
                            _crossing(
                                pct, projection.first_crossing(path, capacity, pct / 100), origin
                            )
                            for pct in ALARMS
                        ],
                        planning=PlanningRead(
                            limit=capacity * share,
                            status=planned.status.value,
                            day=planned.day,
                            at=None
                            if planned.day is None
                            else origin + timedelta(days=planned.day),
                            request_by_day=request_day,
                            request_by=None
                            if request_day is None
                            else origin + timedelta(days=request_day),
                            overdue=request_day is not None and request_day < 0,
                        ),
                        horizons=[
                            HorizonRead(
                                days=days,
                                demand=float(path[days]),
                                share=float(path[days] / capacity) if capacity > 0 else None,
                            )
                            for days in HORIZONS
                            if days <= data.horizon_days
                        ],
                    )
                )
        resources.append(
            ResourceResult(
                resource=resource,
                unit=unit,
                kind="usage" if resource in USAGE else "request",
                present=present,
                capacity=capacity,
                per_group=per_group,
                cases=cases,
            )
        )
    fit = projection.groups_that_fit(fits, data.threshold_pct, data.reserve_pct)
    unknown = [
        name for name in get_args(Resource) if name not in USAGE and name not in fit.by_resource
    ]
    return ScenarioResult(
        cluster_id=cluster.cluster_id,
        dataset=_dataset(cluster),
        origin=origin,
        stale=summary.stale,
        horizon_days=data.horizon_days,
        lead_days=data.lead_days,
        threshold_pct=data.threshold_pct,
        reserve_pct=data.reserve_pct,
        days_per_month=DAYS_PER_MONTH,
        resources=resources,
        first_bottleneck=first,
        fit=FitRead(
            by_resource=fit.by_resource,
            groups=fit.groups,
            limited_by=fit.limited_by,
            # A resource without measurements is a constraint not known either.
            conditional=fit.conditional or bool(unknown),
        ),
    )
