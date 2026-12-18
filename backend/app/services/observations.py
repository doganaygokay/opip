"""Read models for stored data: latest values and data quality."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Interval, func, select, true, type_coerce
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, selectinload

from app.models import (
    BatchStatus,
    Cluster,
    ClusterMetric,
    DataQualityResult,
    ImportBatch,
    ImportedFile,
    MetricLevel,
    MetricSeries,
    SourceType,
)
from app.schemas.cluster import DatasetRef
from app.schemas.data import ClusterQuality, ClusterSummary, LevelQuality

# A metric that stopped this long before the newest observation is not shown as current.
MAX_LAG = timedelta(hours=3)


def _clusters(session: Session, slug: str | None) -> list[Cluster]:
    query = (
        select(Cluster).options(selectinload(Cluster.active_dataset)).order_by(Cluster.cluster_id)
    )
    if slug:
        query = query.where(Cluster.cluster_id == slug)
    return list(session.scalars(query))


def _dataset(cluster: Cluster) -> DatasetRef | None:
    return DatasetRef.model_validate(cluster.active_dataset) if cluster.active_dataset else None


def _stale(
    cluster: Cluster, last: datetime | None, interval_seconds: int | None, batch: timedelta | None
) -> bool | None:
    """Whether data is older than two imports or three observations, whichever is longer, plus
    two batches: a collector publishes a period only when it is over."""
    if last is None or interval_seconds is None or SourceType(cluster.source_type).is_synthetic:
        return None
    tolerance = max(
        timedelta(minutes=2 * cluster.import_interval_minutes),
        timedelta(seconds=3 * interval_seconds),
    ) + 2 * (batch or timedelta())
    return datetime.now(UTC) - last > tolerance


def _batch_lengths(session: Session, clusters: list[Cluster]) -> dict[int, timedelta]:
    """The period of the newest imported file of each cluster."""
    newest = (
        select(
            ImportBatch.cluster_id,
            type_coerce(ImportedFile.period_end - ImportedFile.period_start, Interval),
        )
        .join(ImportedFile, ImportedFile.batch_id == ImportBatch.id)
        .where(
            ImportBatch.cluster_id.in_([cluster.id for cluster in clusters]),
            ImportBatch.status == BatchStatus.IMPORTED,
        )
        .ext(distinct_on(ImportBatch.cluster_id))
        .order_by(ImportBatch.cluster_id, ImportedFile.period_end.desc())
    )
    return {cluster_pk: length for cluster_pk, length in session.execute(newest)}


def summaries(session: Session, slug: str | None) -> list[ClusterSummary]:
    clusters = _clusters(session, slug)
    latest = (
        select(ClusterMetric.timestamp, ClusterMetric.value)
        .where(ClusterMetric.series_id == MetricSeries.id)
        .order_by(ClusterMetric.timestamp.desc())
        .limit(1)
        .lateral()
    )
    rows = session.execute(
        select(
            MetricSeries.cluster_id, MetricSeries.metric_name, latest.c.timestamp, latest.c.value
        )
        .join(
            Cluster,
            (Cluster.id == MetricSeries.cluster_id)
            & (Cluster.active_dataset_id == MetricSeries.dataset_id),
        )
        .join(latest, true())
        .where(
            MetricSeries.level == MetricLevel.CLUSTER,
            Cluster.id.in_([cluster.id for cluster in clusters]),
        )
    ).all()
    lengths = _batch_lengths(session, clusters)
    intervals = {
        cluster_pk: seconds
        for cluster_pk, seconds in session.execute(
            select(DataQualityResult.cluster_id, DataQualityResult.interval_seconds)
            .join(
                Cluster,
                (Cluster.id == DataQualityResult.cluster_id)
                & (Cluster.active_dataset_id == DataQualityResult.dataset_id),
            )
            .where(DataQualityResult.level == MetricLevel.CLUSTER)
        )
    }
    result = []
    for cluster in clusters:
        own = [row for row in rows if row[0] == cluster.id]
        newest = max((row[2] for row in own), default=None)
        result.append(
            ClusterSummary(
                cluster_id=cluster.cluster_id,
                display_name=cluster.display_name,
                environment=cluster.environment,
                enabled=cluster.enabled,
                dataset=_dataset(cluster),
                timestamp=newest,
                stale=_stale(cluster, newest, intervals.get(cluster.id), lengths.get(cluster.id)),
                values={row[1]: row[3] for row in own if newest and newest - row[2] <= MAX_LAG},
                cpu_warning_pct=cluster.cpu_warning_pct,
                memory_warning_pct=cluster.memory_warning_pct,
                pod_warning_pct=cluster.pod_warning_pct,
            )
        )
    return result


def data_quality(session: Session, slug: str | None) -> list[ClusterQuality]:
    clusters = _clusters(session, slug)
    lengths = _batch_lengths(session, clusters)
    result = []
    for cluster in clusters:
        levels = session.scalars(
            select(DataQualityResult)
            .where(
                DataQualityResult.cluster_id == cluster.id,
                DataQualityResult.dataset_id == cluster.active_dataset_id,
            )
            .order_by(DataQualityResult.level)
        ).all()
        # Before the first successful import there is no dataset, but there can be rejections.
        in_scope = (
            ImportBatch.dataset_id == cluster.active_dataset_id
            if cluster.active_dataset_id
            else true()
        )
        imported, rejected, invalid, duplicate = session.execute(
            select(
                func.count().filter(ImportBatch.status == BatchStatus.IMPORTED),
                func.count().filter(ImportBatch.status == BatchStatus.REJECTED),
                func.coalesce(func.sum(ImportBatch.records_invalid), 0),
                func.coalesce(func.sum(ImportBatch.records_duplicate), 0),
            ).where(ImportBatch.cluster_id == cluster.id, in_scope)
        ).one()
        stale = _stale(
            cluster,
            max((level.last_timestamp for level in levels), default=None),
            max((level.interval_seconds for level in levels), default=None),
            lengths.get(cluster.id),
        )
        result.append(
            ClusterQuality(
                cluster_id=cluster.cluster_id,
                display_name=cluster.display_name,
                dataset=_dataset(cluster),
                source_folder=cluster.folder_path,
                last_import_success_at=cluster.last_import_success_at,
                min_coverage_pct=cluster.min_coverage_pct,
                stale=stale,
                batches_imported=imported,
                batches_rejected=rejected,
                records_invalid=invalid,
                records_duplicate=duplicate,
                levels=[LevelQuality.model_validate(level) for level in levels],
            )
        )
    return result
