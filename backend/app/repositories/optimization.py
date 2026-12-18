"""Reads the measurements of workloads, a portion at a time."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import groupby

import numpy as np
import numpy.typing as npt
from sqlalchemy import BigInteger, Row, cast, extract, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.models import ClusterMetric, MetricLevel, MetricSeries, WorkloadMetric
from app.repositories.history import EPOCH

FloatArray = npt.NDArray[np.float64]
REPLICAS = "workload_replicas"


@dataclass(frozen=True)
class WorkloadData:
    namespace: str
    kind: str
    name: str
    replicas: FloatArray | None
    # Container name to metric name to one value per interval; NaN where nothing was measured.
    containers: Mapping[str, Mapping[str, FloatArray]]


def count_workloads(session: Session, cluster_pk: int, dataset_pk: int) -> int:
    return (
        session.scalar(
            select(func.count()).where(
                MetricSeries.dataset_id == dataset_pk,
                MetricSeries.cluster_id == cluster_pk,
                MetricSeries.metric_name == REPLICAS,
            )
        )
        or 0
    )


def workloads(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    start: datetime,
    end: datetime,
    interval_seconds: int,
    portion: int = 25,
) -> Iterator[WorkloadData]:
    """Every workload with a measurement in the period, ordered by namespace and name."""
    series = session.execute(
        select(
            MetricSeries.id,
            MetricSeries.namespace,
            MetricSeries.workload_kind,
            MetricSeries.workload_name,
            MetricSeries.container,
            MetricSeries.metric_name,
        )
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.level == MetricLevel.WORKLOAD,
        )
        .order_by(MetricSeries.namespace, MetricSeries.workload_kind, MetricSeries.workload_name)
    ).all()
    grouped = [(key, list(rows)) for key, rows in groupby(series, key=lambda row: row[1:4])]
    size = int((end - start) / timedelta(seconds=interval_seconds))
    for index in range(0, len(grouped), portion):
        part = grouped[index : index + portion]
        values = _values(
            session,
            [row[0] for _, rows in part for row in rows],
            start,
            end,
            interval_seconds,
            size,
        )
        for (namespace, kind, name), rows in part:
            replicas = None
            containers: dict[str, dict[str, FloatArray]] = {}
            for series_pk, _, _, _, container, metric in rows:
                if series_pk not in values:
                    continue
                if metric == REPLICAS:
                    replicas = values[series_pk]
                else:
                    containers.setdefault(container, {})[metric] = values[series_pk]
            if containers:
                yield WorkloadData(namespace, kind, name, replicas, containers)


def _values(
    session: Session,
    series: Sequence[int],
    start: datetime,
    end: datetime,
    interval_seconds: int,
    size: int,
) -> dict[int, FloatArray]:
    point = WorkloadMetric
    seconds = cast(extract("epoch", point.timestamp), BigInteger)
    result = {}
    # One row per series is much faster to transfer than one per measurement.
    for series_pk, times, measured in session.execute(
        select(
            point.series_id,
            func.array_agg(aggregate_order_by(seconds, point.timestamp)),
            func.array_agg(aggregate_order_by(point.value, point.timestamp)),
        )
        .where(point.series_id.in_(series), point.timestamp >= start, point.timestamp < end)
        .group_by(point.series_id)
    ):
        row = np.full(size, np.nan)
        position = (np.array(times) - int(start.timestamp())) // interval_seconds
        inside = (position >= 0) & (position < size)
        row[position[inside]] = np.array(measured, dtype=np.float64)[inside]
        result[series_pk] = row
    return result


def cluster_average(
    session: Session, cluster_pk: int, dataset_pk: int, metric: str, start: datetime, end: datetime
) -> float | None:
    average: float | None = session.scalar(
        select(func.avg(ClusterMetric.value))
        .join(MetricSeries, MetricSeries.id == ClusterMetric.series_id)
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.metric_name == metric,
            ClusterMetric.timestamp >= start,
            ClusterMetric.timestamp < end,
        )
    )
    return average


def container_buckets(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    container: tuple[str, str, str, str],
    metrics: Sequence[str],
    start: datetime,
    end: datetime,
    bucket_seconds: int,
) -> Sequence[Row[str, datetime, float, float]]:
    """Metric, bucket start, average and maximum."""
    namespace, kind, name, container_name = container
    bucket = func.date_bin(timedelta(seconds=bucket_seconds), WorkloadMetric.timestamp, EPOCH)
    return session.execute(
        select(
            MetricSeries.metric_name,
            bucket,
            func.avg(WorkloadMetric.value),
            func.max(WorkloadMetric.value),
        )
        .join(WorkloadMetric, WorkloadMetric.series_id == MetricSeries.id)
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.metric_name.in_(metrics),
            MetricSeries.namespace == namespace,
            MetricSeries.workload_kind == kind,
            MetricSeries.workload_name == name,
            MetricSeries.container == container_name,
            WorkloadMetric.timestamp >= start,
            WorkloadMetric.timestamp < end,
        )
        .group_by(MetricSeries.metric_name, bucket)
        .order_by(bucket)
    ).all()
