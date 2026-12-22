"""Namespace totals from the workload measurements, computed in the database (ADR 015).

A container value is per replica (DATA_CONTRACT.md). At each moment the namespace total is
Σ value x running replicas of its workload; a moment where any value lacks its replica count is left
out for that namespace, never counted as zero. The totals are then averaged per bucket.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.models import MetricSeries, WorkloadMetric
from app.repositories.history import EPOCH

REPLICAS = "workload_replicas"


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
    """`metric` per replica times replicas; `workload_replicas` alone gives running pods."""
    series, points = MetricSeries, WorkloadMetric
    where = [
        series.dataset_id == dataset_pk,
        series.cluster_id == cluster_pk,
        series.metric_name == metric,
        points.timestamp >= start,
        points.timestamp < end,
        visible,
    ]
    if metric == REPLICAS:
        moments = (
            select(
                series.namespace,
                points.timestamp.label("at"),
                func.sum(points.value).label("total"),
                literal(True).label("whole"),
            )
            .join(points, points.series_id == series.id)
            .where(*where)
            .group_by(series.namespace, points.timestamp)
            .subquery()
        )
    else:
        replica_series, replicas = aliased(MetricSeries), aliased(WorkloadMetric)
        moments = (
            select(
                series.namespace,
                points.timestamp.label("at"),
                func.sum(points.value * replicas.value).label("total"),
                func.bool_and(replicas.value.is_not(None)).label("whole"),
            )
            .join(points, points.series_id == series.id)
            .outerjoin(
                replica_series,
                and_(
                    replica_series.dataset_id == series.dataset_id,
                    replica_series.cluster_id == series.cluster_id,
                    replica_series.metric_name == REPLICAS,
                    replica_series.namespace == series.namespace,
                    replica_series.workload_kind == series.workload_kind,
                    replica_series.workload_name == series.workload_name,
                ),
            )
            .outerjoin(
                replicas,
                and_(
                    replicas.series_id == replica_series.id, replicas.timestamp == points.timestamp
                ),
            )
            .where(*where)
            .group_by(series.namespace, points.timestamp)
            .subquery()
        )
    bucket = func.date_bin(timedelta(seconds=bucket_seconds), moments.c.at, EPOCH)
    rows = session.execute(
        select(moments.c.namespace, bucket, func.avg(moments.c.total))
        .where(moments.c.whole)
        .group_by(moments.c.namespace, bucket)
        .order_by(moments.c.namespace, bucket)
    ).all()
    return [NamespaceBucket(row[0], row[1], float(row[2])) for row in rows]


@dataclass(frozen=True)
class Seen:
    namespace: str
    first: datetime
    last: datetime


def namespaces_seen(
    session: Session, *, cluster_pk: int, dataset_pk: int, visible: ColumnElement[bool]
) -> Sequence[Seen]:
    """First and last running pod of each namespace in the dataset: observations, not creation."""
    rows = session.execute(
        select(
            MetricSeries.namespace,
            func.min(WorkloadMetric.timestamp),
            func.max(WorkloadMetric.timestamp),
        )
        .join(WorkloadMetric, WorkloadMetric.series_id == MetricSeries.id)
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.metric_name == REPLICAS,
            visible,
        )
        .group_by(MetricSeries.namespace)
        .order_by(MetricSeries.namespace)
    ).all()
    return [Seen(row[0], row[1], row[2]) for row in rows]
