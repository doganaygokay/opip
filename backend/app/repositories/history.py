"""Time series queries. They read only the active dataset of each cluster."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, Row, Subquery, func, select, true
from sqlalchemy.orm import Session, aliased

from app.models import POINT_TABLES, Cluster, DataQualityResult, MetricLevel, MetricSeries

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Extent:
    """What is stored for a level: end is exclusive."""

    start: datetime
    end: datetime
    interval_seconds: int


def _in_active_dataset(
    series: type[MetricSeries], cluster_pks: Sequence[int]
) -> ColumnElement[bool]:
    return series.cluster_id.in_(cluster_pks) & (
        series.dataset_id
        == select(Cluster.active_dataset_id)
        .where(Cluster.id == series.cluster_id)
        .scalar_subquery()
    )


def extent(session: Session, cluster_pks: Sequence[int], level: MetricLevel) -> Extent | None:
    """The period covered by any of the clusters, and their longest interval."""
    rows = session.execute(
        select(
            DataQualityResult.first_timestamp,
            DataQualityResult.last_timestamp,
            DataQualityResult.interval_seconds,
        )
        .join(
            Cluster,
            (Cluster.id == DataQualityResult.cluster_id)
            & (Cluster.active_dataset_id == DataQualityResult.dataset_id),
        )
        .where(Cluster.id.in_(cluster_pks), DataQualityResult.level == level)
    ).all()
    if not rows:
        return None
    return Extent(
        start=min(row[0] for row in rows),
        end=max(row[1] + timedelta(seconds=row[2]) for row in rows),
        interval_seconds=max(row[2] for row in rows),
    )


@dataclass(frozen=True)
class PointQuery:
    """A metric, or the ratio of two metrics measured at the same time."""

    cluster_pks: Sequence[int]
    level: MetricLevel
    metric: str
    divisor: str | None
    start: datetime
    end: datetime
    node: str | None = None


def _points(query: PointQuery) -> Subquery:
    """Columns cluster_id, node, at and value."""
    points = POINT_TABLES[query.level]
    selected = (
        select(
            MetricSeries.cluster_id,
            MetricSeries.node,
            points.timestamp.label("at"),
            points.value.label("value"),
        )
        .join(points, points.series_id == MetricSeries.id)
        .where(
            _in_active_dataset(MetricSeries, query.cluster_pks),
            MetricSeries.metric_name == query.metric,
            points.timestamp >= query.start,
            points.timestamp < query.end,
        )
    )
    if query.node is not None:
        selected = selected.where(MetricSeries.node == query.node)
    if query.divisor is None:
        return selected.subquery()

    other_series, other = aliased(MetricSeries), aliased(points)
    selected = (
        selected.join(
            other_series,
            (other_series.dataset_id == MetricSeries.dataset_id)
            & (other_series.cluster_id == MetricSeries.cluster_id)
            & (other_series.node == MetricSeries.node)
            & (other_series.metric_name == query.divisor),
        )
        .join(other, (other.series_id == other_series.id) & (other.timestamp == points.timestamp))
        .where(other.value > 0)
        .with_only_columns(
            MetricSeries.cluster_id,
            MetricSeries.node,
            points.timestamp.label("at"),
            (points.value / other.value).label("value"),
        )
    )
    return selected.subquery()


def buckets(
    session: Session, query: PointQuery, bucket_seconds: int
) -> Sequence[Row[int, str, datetime, float, float, float]]:
    """Cluster, node, bucket start, average, minimum, maximum. Empty buckets are absent."""
    points = _points(query)
    bucket = func.date_bin(timedelta(seconds=bucket_seconds), points.c.at, EPOCH)
    return session.execute(
        select(
            points.c.cluster_id,
            points.c.node,
            bucket,
            func.avg(points.c.value),
            func.min(points.c.value),
            func.max(points.c.value),
        )
        .group_by(points.c.cluster_id, points.c.node, bucket)
        .order_by(points.c.cluster_id, points.c.node, bucket)
    ).all()


def statistics(
    session: Session, query: PointQuery
) -> dict[tuple[int, str], tuple[float, float, float, float]]:
    """Average, minimum, maximum and latest value of every series, from single measurements."""
    points = _points(query)
    rows = session.execute(
        select(
            points.c.cluster_id,
            points.c.node,
            func.avg(points.c.value),
            func.min(points.c.value),
            func.max(points.c.value),
            func.max(points.c.at),
        ).group_by(points.c.cluster_id, points.c.node)
    ).all()
    newest = {(row[0], row[1]): row[5] for row in rows}
    latest = {
        (row[0], row[1]): row[3]
        for row in session.execute(
            select(points.c.cluster_id, points.c.node, points.c.at, points.c.value).where(
                points.c.at.in_(set(newest.values()))
            )
        )
        if row[2] == newest[(row[0], row[1])]
    }
    return {(row[0], row[1]): (row[2], row[3], row[4], latest[(row[0], row[1])]) for row in rows}


def export_rows(
    session: Session,
    cluster_pks: Sequence[int],
    level: MetricLevel,
    metrics: Sequence[str],
    start: datetime,
    end: datetime,
    node: str | None,
) -> Iterator[Row[int, str, str, datetime, float, bool]]:
    """Single measurements, read in portions so that a long period needs little memory."""
    points = POINT_TABLES[level]
    query = (
        select(
            MetricSeries.cluster_id,
            MetricSeries.metric_name,
            MetricSeries.node,
            points.timestamp,
            points.value,
            points.suspect,
        )
        .join(points, points.series_id == MetricSeries.id)
        .where(
            _in_active_dataset(MetricSeries, cluster_pks),
            MetricSeries.metric_name.in_(metrics),
            points.timestamp >= start,
            points.timestamp < end,
        )
        .order_by(MetricSeries.id, points.timestamp)
        .execution_options(yield_per=5000)
    )
    if node is not None:
        query = query.where(MetricSeries.node == node)
    yield from session.execute(query)


def latest_node_values(
    session: Session, cluster_pk: int
) -> Sequence[Row[str, str, str, datetime, float]]:
    """Node, role, metric name, timestamp and value of the newest measurement of every node
    series."""
    points = POINT_TABLES[MetricLevel.NODE]
    latest = (
        select(points.timestamp, points.value)
        .where(points.series_id == MetricSeries.id)
        .order_by(points.timestamp.desc())
        .limit(1)
        .lateral()
    )
    return session.execute(
        select(
            MetricSeries.node,
            MetricSeries.node_role,
            MetricSeries.metric_name,
            latest.c.timestamp,
            latest.c.value,
        )
        .join(latest, true())
        .where(
            _in_active_dataset(MetricSeries, [cluster_pk]), MetricSeries.level == MetricLevel.NODE
        )
        .order_by(MetricSeries.node)
    ).all()
