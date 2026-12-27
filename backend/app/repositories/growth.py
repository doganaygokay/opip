"""Namespace totals for application groups (ADR 015).

A container value is per replica (DATA_CONTRACT.md). At each moment the namespace total is
Σ value x running replicas of its workload; a moment where any value lacks its replica count is left
out for that namespace, never counted as zero. `refresh_hours` writes these totals per hour into
namespace_hours when data is imported; the page reads only that table, never the raw points.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Float,
    Integer,
    String,
    case,
    column,
    delete,
    func,
    literal,
    null,
    or_,
    select,
    text,
    true,
    union_all,
    values,
)
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql import Subquery

from app.models import (
    ClusterMetric,
    Dataset,
    MetricSeries,
    NamespaceHour,
    NamespaceLifecycle,
    WorkloadMetric,
)
from app.repositories.history import EPOCH

REPLICAS = "workload_replicas"
# Metrics kept per namespace and hour: per replica values, and the replicas themselves.
METRICS = (
    "container_cpu_request",
    "container_cpu_usage",
    "container_cpu_limit",
    "container_memory_request",
    "container_memory_working_set",
    "container_memory_limit",
    REPLICAS,
)
HOUR = timedelta(hours=1)

# Moments: the concurrent total of each namespace at each timestamp, and whether every value had its
# replica count. Replicas alone give running pods. Then one row per namespace and hour.
_REFRESH = text(
    """
    INSERT INTO namespace_hours
        (dataset_id, cluster_id, metric_name, namespace, hour, total, moments, first_at, last_at)
    SELECT :dataset, :cluster, metric_name, namespace,
           date_bin('1 hour', at, :epoch), sum(total), count(*), min(at), max(at)
    FROM (
        SELECT series.metric_name, series.namespace, point.timestamp AS at,
               sum(point.value) AS total, true AS whole
        FROM metric_series AS series
        JOIN workload_metrics AS point ON point.series_id = series.id
        WHERE series.dataset_id = :dataset AND series.cluster_id = :cluster
          AND series.metric_name = :replicas
          AND point.timestamp >= :start AND point.timestamp < :end
        GROUP BY series.metric_name, series.namespace, point.timestamp
        UNION ALL
        SELECT series.metric_name, series.namespace, point.timestamp AS at,
               sum(point.value * replicas.value) AS total,
               bool_and(replicas.value IS NOT NULL) AS whole
        FROM metric_series AS series
        JOIN workload_metrics AS point ON point.series_id = series.id
        LEFT JOIN metric_series AS replica_series
          ON replica_series.dataset_id = series.dataset_id
         AND replica_series.cluster_id = series.cluster_id
         AND replica_series.metric_name = :replicas
         AND replica_series.namespace = series.namespace
         AND replica_series.workload_kind = series.workload_kind
         AND replica_series.workload_name = series.workload_name
        LEFT JOIN workload_metrics AS replicas
          ON replicas.series_id = replica_series.id AND replicas.timestamp = point.timestamp
        WHERE series.dataset_id = :dataset AND series.cluster_id = :cluster
          AND series.metric_name = ANY(:metrics)
          AND point.timestamp >= :start AND point.timestamp < :end
        GROUP BY series.metric_name, series.namespace, point.timestamp
    ) AS moments
    WHERE whole
    GROUP BY metric_name, namespace, date_bin('1 hour', at, :epoch)
    """
)


CREATED = "namespace_created"
# One row per namespace and creation time; a repeated import only widens what was seen.
_LIFECYCLES = text(
    """
    INSERT INTO namespace_lifecycles
        (dataset_id, cluster_id, namespace, created_at, first_seen, last_seen)
    SELECT :dataset, :cluster, series.namespace, to_timestamp(point.value),
           min(point.timestamp), max(point.timestamp)
    FROM metric_series AS series
    JOIN workload_metrics AS point ON point.series_id = series.id
    WHERE series.dataset_id = :dataset AND series.cluster_id = :cluster
      AND series.metric_name = :created
      AND point.timestamp >= :start AND point.timestamp < :end
    GROUP BY series.namespace, point.value
    ON CONFLICT (dataset_id, cluster_id, namespace, created_at) DO UPDATE SET
        first_seen = LEAST(namespace_lifecycles.first_seen, excluded.first_seen),
        last_seen = GREATEST(namespace_lifecycles.last_seen, excluded.last_seen)
    """
)


def hour_of(moment: datetime) -> datetime:
    """Start of the hour of a moment, counted from the epoch in UTC like date_bin."""
    return EPOCH + (moment - EPOCH) // HOUR * HOUR


def refresh_hours(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    start: datetime,
    end: datetime,
) -> None:
    """Recalculate the whole hours from the hour of start to the hour before end; safe to repeat."""
    first, stop = hour_of(start), hour_of(end - timedelta(microseconds=1)) + HOUR
    session.execute(
        delete(NamespaceHour).where(
            NamespaceHour.dataset_id == dataset_pk,
            NamespaceHour.cluster_id == cluster_pk,
            NamespaceHour.hour >= first,
            NamespaceHour.hour < stop,
        )
    )
    session.execute(
        _REFRESH,
        {
            "dataset": dataset_pk,
            "cluster": cluster_pk,
            "replicas": REPLICAS,
            "metrics": [metric for metric in METRICS if metric != REPLICAS],
            "start": first,
            "end": stop,
            "epoch": EPOCH,
        },
    )


def refresh_lifecycles(
    session: Session, *, cluster_pk: int, dataset_pk: int, start: datetime, end: datetime
) -> None:
    """Add the creation times seen from start to end to the lifecycles; safe to repeat."""
    session.execute(
        _LIFECYCLES,
        {
            "dataset": dataset_pk,
            "cluster": cluster_pk,
            "created": CREATED,
            "start": start,
            "end": end,
        },
    )


def lifecycles(
    session: Session, *, cluster_pk: int, dataset_pk: int, visible: ColumnElement[bool]
) -> Sequence[NamespaceLifecycle]:
    return session.scalars(
        select(NamespaceLifecycle)
        .where(
            NamespaceLifecycle.dataset_id == dataset_pk,
            NamespaceLifecycle.cluster_id == cluster_pk,
            visible,
        )
        .order_by(NamespaceLifecycle.namespace, NamespaceLifecycle.created_at)
    ).all()


@dataclass(frozen=True)
class NamespaceBucket:
    namespace: str
    at: datetime
    # Average over the moments of the bucket of the concurrent namespace total.
    value: float


def namespace_buckets(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    metric: str,
    start: datetime,
    end: datetime,
    bucket_seconds: int,
    visible: ColumnElement[bool],
) -> Sequence[NamespaceBucket]:
    """`metric` per replica times replicas; `workload_replicas` alone gives running pods.

    start and end are whole hours and bucket_seconds a whole number of hours. So every bucket is
    made of whole hours; its average is the sum of their totals over the sum of their moments.
    """
    hours = NamespaceHour
    bucket = func.date_bin(timedelta(seconds=bucket_seconds), hours.hour, EPOCH)
    rows = session.execute(
        select(hours.namespace, bucket, func.sum(hours.total) / func.sum(hours.moments))
        .where(
            hours.dataset_id == dataset_pk,
            hours.cluster_id == cluster_pk,
            hours.metric_name == metric,
            hours.hour >= start,
            hours.hour < end,
            visible,
        )
        .group_by(hours.namespace, bucket)
        .order_by(hours.namespace, bucket)
    ).all()
    return [NamespaceBucket(row[0], row[1], float(row[2])) for row in rows]


@dataclass(frozen=True)
class GroupStatistics:
    """Statistics of the group totals of one metric, as consumption.summarise computes them."""

    group: str
    metric: str
    mean: float
    median: float
    p90: float
    p95: float
    maximum: float
    samples: int


def group_statistics(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    members: Mapping[str, str],
    metrics: Collection[str],
    start: datetime,
    end: datetime,
    bucket_seconds: int,
    visible: ColumnElement[bool],
) -> Sequence[GroupStatistics]:
    """Group totals per bucket and their statistics, in the database. `members` maps namespace to
    group; start, end and bucket_seconds as in namespace_buckets.

    The same rules as consumption.group_totals: at each bucket the environments of a group are added
    up; an environment counts from its first to its last bucket with a value, and a bucket where one
    of them has none is left out. Percentiles interpolate linearly, like numpy.percentile.
    """
    if not members:
        return []
    groups = sorted(set(members.values()))
    metric_names = sorted(set(metrics))
    # Numbers instead of names keep the rows narrow, so that the sorts stay in memory.
    member = values(column("namespace", String), column("grp", Integer), name="members").data(
        [(namespace, groups.index(group)) for namespace, group in sorted(members.items())]
    )
    metric_id = case(
        {name: index for index, name in enumerate(metric_names)}, value=NamespaceHour.metric_name
    )
    hours = NamespaceHour
    size = timedelta(seconds=bucket_seconds)
    at = func.date_bin(size, hours.hour, EPOCH)

    def namespace_buckets() -> Subquery:
        """Metric, group, namespace, bucket and value. A subquery, not a CTE: each use is its own
        scan, so that the database can split it over parallel workers."""
        selected = (
            select(
                metric_id.label("metric"),
                member.c.grp.label("grp"),
                hours.namespace.label("namespace"),
            )
            .join(member, member.c.namespace == hours.namespace)
            .where(
                hours.dataset_id == dataset_pk,
                hours.cluster_id == cluster_pk,
                hours.metric_name.in_(metric_names),
                hours.hour >= start,
                hours.hour < end,
                visible,
            )
        )
        if size == HOUR:
            # One stored hour is one bucket: nothing to add up.
            return selected.add_columns(
                hours.hour.label("at"), (hours.total / hours.moments).label("value")
            ).subquery("buckets")
        return (
            selected.add_columns(
                at.label("at"), (func.sum(hours.total) / func.sum(hours.moments)).label("value")
            )
            .group_by(metric_id, member.c.grp, hours.namespace, at)
            .subquery("buckets")
        )

    buckets = namespace_buckets()
    present = select(
        buckets.c.metric,
        buckets.c.grp,
        buckets.c.at,
        func.sum(buckets.c.value).label("total"),
        func.count().label("present"),
        literal(0).label("delta"),
    ).group_by(buckets.c.metric, buckets.c.grp, buckets.c.at)
    # First and last hour of each environment and metric: two index lookups each, no scan.
    names = values(column("metric_name", String), column("metric", Integer), name="names").data(
        [(name, index) for index, name in enumerate(metric_names)]
    )
    edges = (
        select(func.min(hours.hour).label("first"), func.max(hours.hour).label("last"))
        .where(
            hours.dataset_id == dataset_pk,
            hours.cluster_id == cluster_pk,
            hours.metric_name == names.c.metric_name,
            hours.namespace == member.c.namespace,
            hours.hour >= start,
            hours.hour < end,
            visible,
        )
        .lateral("edges")
    )
    spans = (
        select(
            names.c.metric,
            member.c.grp,
            func.date_bin(size, edges.c.first, EPOCH).label("first"),
            func.date_bin(size, edges.c.last, EPOCH).label("last"),
        )
        .select_from(names.join(member, true()).join(edges, true()))
        .where(edges.c.first.is_not(None))
        .cte("spans")
    )
    no_total, no_count = null().cast(Float), null().cast(Integer)
    # +1 where an environment starts, -1 after its last bucket: their running sum is the number of
    # environments that exist at a bucket. A bucket is whole when all of them have a value there.
    events = union_all(
        present,
        select(spans.c.metric, spans.c.grp, spans.c.first, no_total, no_count, literal(1)),
        select(spans.c.metric, spans.c.grp, spans.c.last + size, no_total, no_count, literal(-1)),
    ).subquery("events")
    covered = select(
        events.c.metric,
        events.c.grp,
        events.c.total,
        events.c.present,
        func.sum(events.c.delta)
        .over(partition_by=(events.c.metric, events.c.grp), order_by=events.c.at)
        .label("existing"),
    ).subquery("covered")
    total = covered.c.total
    session.execute(text("SET LOCAL work_mem = '128MB'"))
    rows = session.execute(
        select(
            covered.c.grp,
            covered.c.metric,
            func.avg(total),
            func.percentile_cont(0.5).within_group(total),
            func.percentile_cont(0.9).within_group(total),
            func.percentile_cont(0.95).within_group(total),
            func.max(total),
            func.count(),
        )
        .where(covered.c.present.is_not(None), covered.c.present == covered.c.existing)
        .group_by(covered.c.grp, covered.c.metric)
    ).all()
    return [
        GroupStatistics(
            group=groups[row[0]],
            metric=metric_names[row[1]],
            mean=float(row[2]),
            median=float(row[3]),
            p90=float(row[4]),
            p95=float(row[5]),
            maximum=float(row[6]),
            samples=int(row[7]),
        )
        for row in sorted(rows, key=lambda row: (groups[row[0]], metric_names[row[1]]))
    ]


@dataclass(frozen=True)
class Seen:
    namespace: str
    first: datetime
    last: datetime


def namespaces_seen(
    session: Session, *, cluster_pk: int, dataset_pk: int, visible: ColumnElement[bool]
) -> Sequence[Seen]:
    """First and last running pod of each namespace in the dataset: observations, not creation."""
    hours = NamespaceHour
    rows = session.execute(
        select(hours.namespace, func.min(hours.first_at), func.max(hours.last_at))
        .where(
            hours.dataset_id == dataset_pk,
            hours.cluster_id == cluster_pk,
            hours.metric_name == REPLICAS,
            visible,
        )
        .group_by(hours.namespace)
        .order_by(hours.namespace)
    ).all()
    return [Seen(row[0], row[1], row[2]) for row in rows]


def pending_before(session: Session, dataset_pk: int) -> datetime | None:
    """Hours before this time have no namespace totals yet; None when all have."""
    return session.scalar(
        select(Dataset.namespace_hours_pending_before).where(Dataset.id == dataset_pk)
    )


# --- Remaining group capacity (ADR 017) -------------------------------------------------------


def hour_range(
    session: Session, *, cluster_pk: int, dataset_pk: int
) -> tuple[datetime, datetime] | None:
    """First and newest hour with namespace totals."""
    row = session.execute(
        select(func.min(NamespaceHour.hour), func.max(NamespaceHour.hour)).where(
            NamespaceHour.dataset_id == dataset_pk,
            NamespaceHour.cluster_id == cluster_pk,
            NamespaceHour.metric_name == REPLICAS,
        )
    ).one()
    return None if row[1] is None else (row[0], row[1])


def hour_values(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    hour: datetime,
    metrics: Collection[str],
    visible: ColumnElement[bool],
) -> dict[tuple[str, str], float]:
    """(namespace, metric) to the namespace's mean concurrent total in one hour."""
    hours = NamespaceHour
    rows = session.execute(
        select(hours.namespace, hours.metric_name, hours.total / hours.moments).where(
            hours.dataset_id == dataset_pk,
            hours.cluster_id == cluster_pk,
            hours.metric_name.in_(sorted(metrics)),
            hours.hour == hour,
            visible,
        )
    ).all()
    return {(row[0], row[1]): float(row[2]) for row in rows}


def cluster_means(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    metrics: Collection[str],
    start: datetime,
    end: datetime,
) -> dict[str, float]:
    """Mean of each cluster metric over [start, end); a metric without points is left out."""
    rows = session.execute(
        select(MetricSeries.metric_name, func.avg(ClusterMetric.value))
        .join(ClusterMetric, ClusterMetric.series_id == MetricSeries.id)
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.metric_name.in_(sorted(metrics)),
            ClusterMetric.timestamp >= start,
            ClusterMetric.timestamp < end,
        )
        .group_by(MetricSeries.metric_name)
    ).all()
    return {row[0]: float(row[1]) for row in rows}


def _running(series: Any, start: datetime, end: datetime) -> ColumnElement[bool]:
    return (
        select(WorkloadMetric.series_id)
        .where(
            WorkloadMetric.series_id == series.id,
            WorkloadMetric.timestamp >= start,
            WorkloadMetric.timestamp < end,
        )
        .exists()
    )


def without_limits(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    start: datetime,
    end: datetime,
    visible: ColumnElement[bool],
) -> set[str]:
    """Namespaces with a container that ran in [start, end) without a CPU or a memory limit there.

    A container that runs has a usage series; a limit that is not set has no series at all."""
    usage = aliased(MetricSeries, name="usage")
    conditions = []
    for metric in ("container_cpu_limit", "container_memory_limit"):
        limit = aliased(MetricSeries, name=metric)
        conditions.append(
            ~select(limit.id)
            .where(
                limit.dataset_id == usage.dataset_id,
                limit.cluster_id == usage.cluster_id,
                limit.metric_name == metric,
                limit.namespace == usage.namespace,
                limit.workload_kind == usage.workload_kind,
                limit.workload_name == usage.workload_name,
                limit.container == usage.container,
                _running(limit, start, end),
            )
            .exists()
        )
    rows = session.scalars(
        select(usage.namespace)
        .where(
            usage.dataset_id == dataset_pk,
            usage.cluster_id == cluster_pk,
            usage.metric_name == "container_cpu_usage",
            visible,
            _running(usage, start, end),
            or_(*conditions),
        )
        .distinct()
    ).all()
    return set(rows)
