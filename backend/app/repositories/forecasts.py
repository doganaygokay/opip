"""Queries of the forecasting service. Measurements come from a given dataset."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.models import ClusterMetric, ForecastPoint, MetricSeries
from app.repositories.history import EPOCH


def cluster_averages(
    session: Session,
    *,
    cluster_pk: int,
    dataset_pk: int,
    metrics: Sequence[str],
    start: datetime,
    end: datetime,
    bucket_seconds: int,
) -> Sequence[Row[str, datetime, float]]:
    """Metric, bucket start and average. Empty buckets are absent."""
    bucket = func.date_bin(timedelta(seconds=bucket_seconds), ClusterMetric.timestamp, EPOCH)
    return session.execute(
        select(MetricSeries.metric_name, bucket, func.avg(ClusterMetric.value))
        .join(ClusterMetric, ClusterMetric.series_id == MetricSeries.id)
        .where(
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.metric_name.in_(metrics),
            ClusterMetric.timestamp >= start,
            ClusterMetric.timestamp < end,
        )
        .group_by(MetricSeries.metric_name, bucket)
    ).all()


def peaks(session: Session, series_pks: Sequence[int]) -> dict[int, float]:
    rows = session.execute(
        select(ForecastPoint.series_id, func.max(ForecastPoint.value))
        .where(ForecastPoint.series_id.in_(series_pks))
        .group_by(ForecastPoint.series_id)
    )
    return {row[0]: row[1] for row in rows}


def points(session: Session, series_pk: int) -> Sequence[ForecastPoint]:
    return session.scalars(
        select(ForecastPoint)
        .where(ForecastPoint.series_id == series_pk)
        .order_by(ForecastPoint.timestamp)
    ).all()
