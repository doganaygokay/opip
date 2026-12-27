"""Application groups from the workload history, and growth scenarios against the newest measured
capacity (ADR 015). Stored forecasts are read by the interface, never changed here."""

from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Any, get_args

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.growth import consumption, grouping, namespaces, projection, remaining
from app.auth.principal import current_scope
from app.core.errors import InvalidInputError, NotFoundError
from app.models import AppGroupMapping, Cluster, MetricLevel, NamespaceHour, NamespaceLifecycle
from app.repositories import growth as repository
from app.repositories import history as history_repository
from app.schemas.cluster import DatasetRef
from app.schemas.growth import (
    BusinessCount,
    CapacityResourceRead,
    CapacityScenarioRead,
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
    NamespaceFit,
    NamespaceRead,
    NamespaceView,
    Opening,
    PerNamespace,
    PlanningRead,
    ProfileRead,
    RateRead,
    RemainingView,
    Resource,
    ResourceResult,
    RoomRead,
    RoomResource,
    ScenarioRequest,
    ScenarioResult,
    Statistics,
    TypicalGroup,
    YoungGroupRead,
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


def _lives(session: Session, cluster: Cluster) -> list[namespaces.Life]:
    if cluster.active_dataset_id is None:
        return []
    return [
        namespaces.Life(item.namespace, item.created_at, item.first_seen, item.last_seen)
        for item in repository.lifecycles(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,
            visible=current_scope.get().namespace_condition(NamespaceLifecycle.namespace),
        )
    ]


def _grouping(
    session: Session, cluster: Cluster, lives: Sequence[namespaces.Life] | None = None
) -> tuple[grouping.Grouping, dict[str, repository.Seen]]:
    """Groups of the namespaces seen in the metrics and in the inventory, empty ones too."""
    visible = current_scope.get().namespace_condition(NamespaceHour.namespace)
    if cluster.active_dataset_id is None:
        return grouping.classify([]), {}
    seen = {
        item.namespace: item
        for item in repository.namespaces_seen(
            session, cluster_pk=cluster.id, dataset_pk=cluster.active_dataset_id, visible=visible
        )
    }
    names = set(seen) | {
        life.namespace for life in (_lives(session, cluster) if lives is None else lives)
    }
    manual = [
        grouping.ManualMapping(item.namespace, item.group_name, item.environment)
        for item in _mappings(session, cluster)
        if item.namespace in names
    ]
    return grouping.classify(sorted(names), manual), seen


def _created(lives: Sequence[namespaces.Life]) -> dict[str, datetime]:
    """The creation time of the newest life of each namespace."""
    result: dict[str, datetime] = {}
    for life in sorted(lives, key=lambda item: item.created):
        result[life.namespace] = life.created
    return result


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
        firsts = sorted(
            (seen[namespace].first, env)
            for env, namespace in environments.items()
            if namespace in seen
        )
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


def _period(
    stored: history_repository.Extent, days: int, pending: datetime | None
) -> tuple[datetime, datetime, int] | None:
    """Whole hours: the stored totals are hourly. The period ends with the bucket of the newest
    measurement and starts at the bucket of its first day, or where the summarised hours start."""
    bucket = ceil(max(BUCKET_SECONDS, stored.interval_seconds) / BUCKET_SECONDS) * BUCKET_SECONDS
    end = _bucket_of(stored.end - timedelta(seconds=stored.interval_seconds), bucket) + timedelta(
        seconds=bucket
    )
    start = _bucket_of(max(stored.start, end - timedelta(days=days)), bucket)
    if pending is not None and pending > start:
        start = _bucket_of(pending - timedelta(microseconds=1), bucket) + timedelta(seconds=bucket)
    return None if start >= end else (start, end, bucket)


def groups(session: Session, slug: str, *, days: int, environment: str | None = None) -> GroupView:
    cluster = get_cluster(session, slug)
    scope = current_scope.get()
    lives = _lives(session, cluster)
    created = _created(lives)
    found, seen = _grouping(session, cluster, lives)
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
    period = _period(stored, days, pending)
    if period is None:
        return empty
    start, end, bucket = period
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
                    first_observed=seen[namespace].first if namespace in seen else None,
                    last_observed=seen[namespace].last if namespace in seen else None,
                    created=created.get(namespace),
                )
                for env, namespace in environments.items()
            ],
            first_observed=min(
                (seen[namespace].first for namespace in environments.values() if namespace in seen),
                default=None,
            ),
            created=min(
                (created[namespace] for namespace in environments.values() if namespace in created),
                default=None,
            ),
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


# --- Namespace capacity (ADR 016) -------------------------------------------------------------

# Resource to demand, capacity, unit and the namespace metric of what one namespace needs.
ROOMS: dict[RoomResource, tuple[str, str, str, str]] = {
    "cpu_request": (
        "cluster_cpu_request",
        "cluster_cpu_allocatable",
        "cores",
        "container_cpu_request",
    ),
    "memory_request": (
        "cluster_memory_request",
        "cluster_memory_allocatable",
        "bytes",
        "container_memory_request",
    ),
    "pods": ("cluster_pods_running", "cluster_pods_max", "count", repository.REPLICAS),
}
DEFAULT_INTERVAL = timedelta(minutes=15)


def _rate(found: namespaces.Rate) -> RateRead:
    return RateRead(
        window_days=found.window_days,
        covered_days=found.covered_days,
        events=found.events,
        per_day=found.per_day,
        per_month=None if found.per_day is None else found.per_day * DAYS_PER_MONTH,
        complete=found.complete,
    )


def namespace_capacity(
    session: Session,
    slug: str,
    *,
    days: int,
    window_days: int,
    threshold_pct: int,
    reserve_pct: int,
) -> NamespaceView:
    """Namespaces from the inventory, how fast they open and close, and how many more fit."""
    cluster = get_cluster(session, slug)
    scope = current_scope.get()
    lives = _lives(session, cluster)
    stored = history_repository.extent(session, [cluster.id], MetricLevel.WORKLOAD)
    interval = timedelta(seconds=stored.interval_seconds) if stored else DEFAULT_INTERVAL
    inv = namespaces.inventory(lives, interval)
    found, seen = _grouping(session, cluster, lives)
    group_of = {
        namespace: (name, env)
        for name, environments in found.groups.items()
        for env, namespace in environments.items()
    }
    summary = observations.summaries(session, slug)[0]

    # What each namespace that exists uses: the mean of its concurrent total over the period.
    # Without an inventory, the namespaces seen in the metrics stand for those that exist.
    current = sorted({life.namespace for life in inv.current} if inv else set(seen))
    means: dict[tuple[str, str], float] = {}
    statistics: dict[RoomResource, list[consumption.Summary]] = {key: [] for key in ROOMS}
    period = None
    if stored and current and cluster.active_dataset_id is not None:
        period = _period(
            stored, days, repository.pending_before(session, cluster.active_dataset_id)
        )
    if period is not None:
        start, end, bucket = period
        expected = max(1, ceil((end - start).total_seconds() / bucket))
        rows = repository.group_statistics(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,  # type: ignore[arg-type]
            members={namespace: namespace for namespace in current},
            metrics=[metric for *_, metric in ROOMS.values()],
            start=start,
            end=end,
            bucket_seconds=bucket,
            visible=scope.namespace_condition(NamespaceHour.namespace),
        )
        computed = {(row.group, row.metric): row for row in rows}
        for key, (*_, metric) in ROOMS.items():
            for namespace in current:
                row = computed.get((namespace, metric))
                if row is None:
                    statistics[key].append(consumption.summarise({}, expected))
                    continue
                means[(namespace, key)] = row.mean
                statistics[key].append(
                    consumption.Summary(
                        row.mean, row.median, row.p90, row.p95, row.maximum, row.samples, 1.0
                    )
                )
    per_namespace = {
        key: PerNamespace(
            mean=typical.mean,
            median=typical.median,
            namespaces=typical.groups,
            without_data=typical.without_data,
        )
        for key, typical in ((key, consumption.typical(items)) for key, items in statistics.items())
    }

    openings = [namespaces.openings(inv, window) for window in namespaces.WINDOWS] if inv else []
    closings = [namespaces.closings(inv, window) for window in namespaces.WINDOWS] if inv else []
    group_openings = (
        [
            namespaces.group_openings(
                inv,
                {name: list(environments.values()) for name, environments in found.groups.items()},
                window,
            )
            for window in namespaces.WINDOWS
        ]
        if inv
        else []
    )
    opened = namespaces.openings(inv, window_days) if inv else None
    closed = namespaces.closings(inv, window_days) if inv else None
    # Closings are known only for the days the inventory covers; for a shorter inventory they would
    # be a guess, so they count as zero and the view says so.
    closings_assumed = closed is None or not closed.complete
    closed_per_day = 0.0 if closings_assumed or closed is None else closed.per_day or 0.0
    opened_per_day = opened.per_day if opened else None

    rooms: list[RoomRead] = []
    fits: list[projection.Resource] = []
    origin = summary.timestamp
    for key, (demand_metric, capacity_metric, unit, _) in ROOMS.items():
        present = summary.values.get(demand_metric)
        capacity = summary.values.get(capacity_metric)
        per = per_namespace[key].mean
        if present is None or capacity is None or origin is None:
            unknown = CrossingRead(pct=0, status="no_data", day=None, at=None)
            rooms.append(
                RoomRead(
                    resource=key,
                    unit=unit,
                    present=present,
                    capacity=capacity,
                    limit=None,
                    per_namespace=per,
                    fits=None,
                    planning=unknown.model_copy(update={"pct": threshold_pct}),
                    full=unknown.model_copy(update={"pct": 100}),
                )
            )
            continue
        resource = projection.Resource(key, present, capacity, per)
        fits.append(resource)
        found_room = namespaces.room(
            resource,
            threshold_pct=threshold_pct,
            reserve_pct=reserve_pct,
            opened_per_day=opened_per_day,
            closed_per_day=closed_per_day,
        )
        rooms.append(
            RoomRead(
                resource=key,
                unit=unit,
                present=present,
                capacity=capacity,
                limit=found_room.limit,
                per_namespace=per,
                fits=found_room.fits,
                planning=_crossing(threshold_pct, found_room.planning, origin),
                full=_crossing(100, found_room.full, origin),
            )
        )
    fit = projection.groups_that_fit(fits, threshold_pct, reserve_pct)
    newest = inv.newest if inv else None
    ended = set(inv.closed) if inv else set()
    return NamespaceView(
        cluster_id=cluster.cluster_id,
        dataset=_dataset(cluster),
        partial=scope.namespaces is not None,
        source="inventory" if inv else "none",
        inventory_since=inv.since if inv else None,
        inventory_newest=newest,
        origin=origin,
        stale=summary.stale,
        period_start=period[0] if period else None,
        period_end=period[1] if period else None,
        window_days=window_days,
        threshold_pct=threshold_pct,
        reserve_pct=reserve_pct,
        days_per_month=DAYS_PER_MONTH,
        namespaces=[
            NamespaceRead(
                namespace=life.namespace,
                group=group_of.get(life.namespace, (None, None))[0],
                environment=group_of.get(life.namespace, (None, None))[1],
                created=life.created,
                age_days=(newest - life.created).total_seconds() / 86_400 if newest else 0.0,
                first_seen=life.first_seen,
                last_seen=life.last_seen,
                closed=life in ended,
                consumption={
                    key: None if life in ended else means.get((life.namespace, key))
                    for key in ROOMS
                },
            )
            for life in sorted(lives, key=lambda item: (item.namespace, item.created))
        ],
        existing=len(inv.current) if inv else 0,
        openings=[_rate(item) for item in openings],
        closings=[_rate(item) for item in closings],
        group_openings=[_rate(item) for item in group_openings],
        opened_per_day=opened_per_day,
        closed_per_day=closed_per_day,
        closings_assumed=closings_assumed,
        per_namespace=per_namespace,
        rooms=rooms,
        fit=NamespaceFit(
            by_resource=fit.by_resource,
            namespaces=fit.groups,
            limited_by=fit.limited_by,
            conditional=fit.conditional or len(fits) < len(ROOMS),
        ),
    )


# --- Remaining group capacity (ADR 017) -------------------------------------------------------

# Value of a group (remaining.key_of) to the namespace metric it adds up.
CAPACITY_METRICS: dict[str, str] = {
    "cpu_request": "container_cpu_request",
    "cpu_usage": "container_cpu_usage",
    "cpu_limit": "container_cpu_limit",
    "memory_request": "container_memory_request",
    "memory_usage": "container_memory_working_set",
    "memory_limit": "container_memory_limit",
    "pods": repository.REPLICAS,
}
# The same value for the whole cluster: the load the budget already carries.
CLUSTER_LOAD: dict[str, str] = {
    "cpu_request": "cluster_cpu_request",
    "cpu_usage": "cluster_cpu_usage",
    "cpu_limit": "cluster_cpu_limit",
    "memory_request": "cluster_memory_request",
    "memory_usage": "cluster_memory_working_set",
    "memory_limit": "cluster_memory_limit",
    "pods": "cluster_pods_running",
}
CLUSTER_CAPACITY: dict[remaining.ResourceName, str] = {
    "cpu": "cluster_cpu_allocatable",
    "memory": "cluster_memory_allocatable",
    "pods": "cluster_pods_max",
}
CAPACITY_UNITS: dict[remaining.ResourceName, Any] = {
    "cpu": "cores",
    "memory": "bytes",
    "pods": "count",
}
_HOUR = timedelta(hours=1)
# Usage is measured or missing. A request or limit that a running container does not set has no
# series, and the scheduler counts it as nothing; undefined limits are found apart (without_limits).
_MEASURED_ONLY = {"container_cpu_usage", "container_memory_working_set"}


def remaining_capacity(
    session: Session,
    slug: str,
    *,
    maturity_days: int,
    window_days: int,
    safety_pct: float,
    now: datetime | None = None,
) -> RemainingView:
    """How many more application groups and namespaces fit, per kind (request, usage, limit)."""
    cluster = get_cluster(session, slug)
    scope = current_scope.get()
    now = now or datetime.now(UTC)
    base: dict[str, Any] = {
        "cluster_id": cluster.cluster_id,
        "dataset": _dataset(cluster),
        "partial": scope.namespaces is not None,
        "calculated_at": now,
        "maturity_days": maturity_days,
        "window_days": window_days,
        "safety_pct": safety_pct,
    }

    def empty(problem: str) -> RemainingView:
        return RemainingView(
            **base,
            data_hour=None,
            period_start=None,
            period_end=None,
            used_days=None,
            mature=0,
            young=0,
            unknown=0,
            namespaces_per_group=None,
            young_groups=[],
            unknown_groups=[],
            without_limits=0,
            profile=[],
            scenarios=[],
            problems=[problem],
        )

    # The reference needs every group; a role limited to namespaces would get a partial one.
    if scope.namespaces is not None:
        return empty("partial_scope")
    dataset_pk = cluster.active_dataset_id
    extent = (
        None
        if dataset_pk is None
        else repository.hour_range(session, cluster_pk=cluster.id, dataset_pk=dataset_pk)
    )
    if dataset_pk is None or extent is None:
        return empty("no_data")
    first_hour, hour = extent
    end = hour + _HOUR
    start = end - timedelta(days=window_days)
    used_start = max(start, first_hour)
    visible = scope.namespace_condition(NamespaceHour.namespace)

    # The newest hour is the moment of the data: current group values and cluster load both.
    lives = _lives(session, cluster)
    created = {
        life.namespace: life.created
        for life in sorted(lives, key=lambda item: item.created)
        if life.last_seen >= hour and life.created < end
    }
    values = repository.hour_values(
        session,
        cluster_pk=cluster.id,
        dataset_pk=dataset_pk,
        hour=hour,
        metrics=CAPACITY_METRICS.values(),
        visible=visible,
    )
    measured = {namespace for namespace, metric in values if metric == repository.REPLICAS}
    present = measured | set(created)
    found, _ = _grouping(session, cluster, lives)
    members = {
        name: sorted(namespace for namespace in environments.values() if namespace in present)
        for name, environments in found.groups.items()
    }
    members = {name: names for name, names in members.items() if names}
    limitless = repository.without_limits(
        session, cluster_pk=cluster.id, dataset_pk=dataset_pk, start=hour, end=end, visible=visible
    )

    def opened(names: Sequence[str]) -> datetime | None:
        times = [created[name] for name in names if name in created]
        return min(times) if times else None

    def current(names: Sequence[str]) -> dict[str, float]:
        totals: dict[str, float] = {}
        for key, metric in CAPACITY_METRICS.items():
            parts: list[float] = []
            for name in names:
                value = values.get((name, metric))
                if value is not None:
                    parts.append(value)
                elif name not in measured:
                    parts.append(0.0)  # it exists and runs no pod: a measured zero
                elif metric in _MEASURED_ONLY:
                    break  # pods run, the value is missing
                else:
                    parts.append(0.0)
            else:
                totals[key] = sum(parts)
        return totals

    threshold = timedelta(days=maturity_days)
    mature_names = {
        name
        for name, names in members.items()
        if (first := opened(names)) is not None and now - first >= threshold
    }
    rows = repository.group_statistics(
        session,
        cluster_pk=cluster.id,
        dataset_pk=dataset_pk,
        members={namespace: name for name in mature_names for namespace in members[name]},
        metrics=CAPACITY_METRICS.values(),
        start=start,
        end=end,
        bucket_seconds=BUCKET_SECONDS,
        visible=visible,
    )
    statistics = {(row.group, row.metric): row for row in rows}
    items = [
        remaining.Group(
            name=name,
            opened=opened(names),
            namespaces=len(names),
            current=current(names),
            reference={
                key: (statistics[(name, metric)].mean, statistics[(name, metric)].samples)
                for key, metric in CAPACITY_METRICS.items()
                if (name, metric) in statistics
            },
            limits_defined=not any(namespace in limitless for namespace in names),
        )
        for name, names in sorted(members.items())
    ]
    classified = remaining.classify(items, now, maturity_days)
    load = repository.cluster_means(
        session,
        cluster_pk=cluster.id,
        dataset_pk=dataset_pk,
        metrics=[*CLUSTER_LOAD.values(), *CLUSTER_CAPACITY.values()],
        start=hour,
        end=end,
    )
    hours_used = (end - used_start).total_seconds() / 3600
    profile = []
    for kind in remaining.KINDS:
        for resource in remaining.RESOURCES:
            if resource == "pods" and kind != "request":
                continue  # pods are the same for every kind
            found_reference = remaining.reference(classified.mature, kind, resource)
            profile.append(
                ProfileRead(
                    kind=kind,
                    resource=resource,
                    mean=found_reference.mean,
                    groups=found_reference.groups,
                    samples=found_reference.samples,
                    coverage=found_reference.samples / (found_reference.groups * hours_used)
                    if found_reference.groups
                    else None,
                )
            )
    scenarios = []
    for kind in remaining.KINDS:
        result = remaining.scenario(
            kind,
            allocatable={
                resource: load.get(metric) for resource, metric in CLUSTER_CAPACITY.items()
            },
            load={
                resource: load.get(CLUSTER_LOAD[remaining.key_of(kind, resource)])
                for resource in remaining.RESOURCES
            },
            classified=classified,
            safety_pct=safety_pct,
        )
        scenarios.append(
            CapacityScenarioRead(
                kind=kind,
                groups=result.groups,
                namespaces=result.namespaces,
                limited_by=list(result.limited_by),
                problems=list(result.problems),
                resources=[
                    CapacityResourceRead(
                        resource=item.resource,
                        unit=CAPACITY_UNITS[item.resource],
                        allocatable=item.allocatable,
                        budget=item.budget,
                        load=item.load,
                        average=item.average,
                        extra=item.extra,
                        remaining=item.remaining,
                        fits=item.fits,
                        problem=item.problem,
                    )
                    for item in result.resources
                ],
            )
        )
    return RemainingView(
        **base,
        data_hour=hour,
        period_start=start,
        period_end=end,
        used_days=(end - used_start).total_seconds() / 86_400,
        mature=len(classified.mature),
        young=len(classified.young),
        unknown=len(classified.unknown),
        namespaces_per_group=remaining.namespaces_per_group(classified.mature),
        young_groups=[
            YoungGroupRead(
                name=group.name,
                opened=group.opened,
                age_days=(now - group.opened).total_seconds() / 86_400,
                namespaces=group.namespaces,
            )
            for group in classified.young
            if group.opened is not None
        ],
        unknown_groups=[group.name for group in classified.unknown],
        without_limits=sum(1 for group in items if not group.limits_defined),
        profile=profile,
        scenarios=scenarios,
        problems=[],
    )
