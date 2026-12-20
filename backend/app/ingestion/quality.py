"""Completeness of stored data, calculated after each import and kept for the UI."""

import math
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ingestion.catalog import names_for
from app.models import (
    POINT_TABLES,
    BatchStatus,
    DataQualityResult,
    ImportBatch,
    ImportedFile,
    MetricLevel,
    MetricSeries,
)

MAX_GAPS = 20
# A node or workload that is silent for longer, while others still report, was removed.
REMOVED_AFTER = timedelta(days=1)


def recalculate(session: Session, *, cluster_pk: int, dataset_pk: int) -> None:
    session.execute(
        delete(DataQualityResult).where(
            DataQualityResult.cluster_id == cluster_pk, DataQualityResult.dataset_id == dataset_pk
        )
    )
    for level in MetricLevel:
        result = _evaluate(session, cluster_pk, dataset_pk, level)
        if result:
            session.add(result)


def _evaluate(
    session: Session, cluster_pk: int, dataset_pk: int, level: MetricLevel
) -> DataQualityResult | None:
    files = session.execute(
        select(ImportedFile.period_start, ImportedFile.period_end, ImportedFile.interval_seconds)
        .join(ImportBatch, ImportBatch.id == ImportedFile.batch_id)
        .where(
            ImportBatch.cluster_id == cluster_pk,
            ImportBatch.dataset_id == dataset_pk,
            ImportBatch.status == BatchStatus.IMPORTED,
            ImportedFile.level == level,
        )
        .order_by(ImportedFile.period_end)
    ).all()
    points = POINT_TABLES[level]
    per_series = session.execute(
        select(
            MetricSeries.metric_name,
            func.count(),
            func.min(points.timestamp),
            func.max(points.timestamp),
            func.count().filter(points.suspect),
        )
        .join(points, points.series_id == MetricSeries.id)
        .where(
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.level == level,
        )
        .group_by(MetricSeries.id)
    ).all()
    if not files or not per_series:
        return None

    # Periods before the first measurement of the level count as not collected, not as missing:
    # a backfill asks for more history than the source still keeps.
    oldest = min(row[2] for row in per_series)
    period_start = max(min(file[0] for file in files), oldest)
    period_end, interval = files[-1][1], files[-1][2]
    newest = max(row[3] for row in per_series)

    def expected_seconds(first: datetime, last: datetime) -> float:
        """Cluster metrics must exist all the time from their first measurement (a metric added to
        the collector later has no history); nodes and workloads come and go."""
        if level is MetricLevel.CLUSTER:
            return (period_end - max(first, period_start)).total_seconds()
        if newest - last > REMOVED_AFTER:
            return (last - first).total_seconds() + interval
        return (period_end - first).total_seconds()

    expected = sum(
        math.ceil(expected_seconds(first, last) / interval) for _, _, first, last, _ in per_series
    )
    actual = sum(row[1] for row in per_series)
    gaps = _gaps(session, cluster_pk, dataset_pk, level, interval)
    return DataQualityResult(
        cluster_id=cluster_pk,
        dataset_id=dataset_pk,
        level=level,
        first_timestamp=min(row[2] for row in per_series),
        last_timestamp=newest,
        interval_seconds=interval,
        series_count=len(per_series),
        # A producer that changed its interval can deliver more than the latest one implies.
        expected_records=max(expected, actual),
        actual_records=actual,
        suspect_records=sum(row[4] for row in per_series),
        gap_count=len(gaps),
        gaps=[
            {"start": start.isoformat(), "end": end.isoformat()}
            for start, end in sorted(gaps, key=lambda gap: gap[0] - gap[1])[:MAX_GAPS]
        ],
        missing_metrics=sorted(names_for(level) - {row[0] for row in per_series}),
    )


def _gaps(
    session: Session, cluster_pk: int, dataset_pk: int, level: MetricLevel, interval: int
) -> list[tuple[datetime, datetime]]:
    """Periods longer than one interval in which no series of the level has data."""
    points = POINT_TABLES[level]
    stamps = (
        select(points.timestamp.label("at"))
        .join(MetricSeries, MetricSeries.id == points.series_id)
        .where(
            MetricSeries.cluster_id == cluster_pk,
            MetricSeries.dataset_id == dataset_pk,
            MetricSeries.level == level,
        )
        .distinct()
        .subquery()
    )
    pairs = select(
        func.lag(stamps.c.at).over(order_by=stamps.c.at).label("start"), stamps.c.at.label("end")
    ).subquery()
    rows = session.execute(
        select(pairs.c.start, pairs.c.end).where(
            func.extract("epoch", pairs.c.end - pairs.c.start) > interval * 1.5
        )
    )
    return [(start, end) for start, end in rows]
