"""History of measurements: reduction for charts, export, and node details."""

import csv
import io
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import InvalidInputError, NotFoundError
from app.ingestion.catalog import CATALOG, NODE_ROLES
from app.ingestion.quality import REMOVED_AFTER
from app.models import Cluster, DatasetKind, MetricLevel
from app.repositories import history as repository
from app.schemas.history import HistorySeries, MetricHistory, NodeState, SeriesStatistics
from app.services.observations import MAX_LAG

MINUTE, HOUR, DAY = 60, 3600, 86_400
# Bucket widths that are easy to read on a time axis.
BUCKETS = (
    *(minutes * MINUTE for minutes in (1, 5, 15, 30)),
    *(hours * HOUR for hours in (1, 3, 6, 12)),
    *(days * DAY for days in (1, 2, 7, 14, 28)),
)
MAX_CLUSTERS = 6


@dataclass(frozen=True)
class Selection:
    """What the user asked for. The period is [start, end); days counts back from its end."""

    cluster_ids: Sequence[str]
    metrics: Sequence[str]
    node: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    days: int | None = None


@dataclass(frozen=True)
class _Resolved:
    clusters: dict[int, Cluster]
    level: MetricLevel
    # Requested name, metric, divisor and unit.
    metrics: list[tuple[str, str, str | None, str]]
    start: datetime | None
    end: datetime | None
    interval_seconds: int | None


def choose_bucket(period: timedelta, interval_seconds: int, max_points: int) -> int:
    """The finest width that stays within max_points, never finer than the measurements."""
    needed = max(period.total_seconds() / max_points, interval_seconds)
    if needed <= interval_seconds:
        return interval_seconds
    return next((width for width in BUCKETS if width >= needed), BUCKETS[-1])


def _metrics(names: Sequence[str]) -> tuple[MetricLevel, list[tuple[str, str, str | None, str]]]:
    result: list[tuple[str, str, str | None, str]] = []
    levels = set()
    for name in dict.fromkeys(names):
        metric_name, _, divisor_name = name.partition("/")
        metric = CATALOG.get(metric_name)
        divisor = CATALOG.get(divisor_name) if divisor_name else None
        if metric is None or (divisor_name and divisor is None):
            raise InvalidInputError(f"Unknown metric {name}")
        if divisor and (divisor.unit, divisor.level) != (metric.unit, metric.level):
            raise InvalidInputError(f"{name}: both metrics need the same unit and level")
        levels.add(metric.level)
        result.append(
            (name, metric.name, divisor.name, "ratio")
            if divisor
            else (name, metric.name, None, metric.unit)
        )
    if len(levels) != 1:
        raise InvalidInputError("Choose metrics of one level")
    level = levels.pop()
    if level is MetricLevel.WORKLOAD:
        raise InvalidInputError("Workload metrics have no history view yet")
    return level, result


def _clusters(session: Session, slugs: Sequence[str]) -> dict[int, Cluster]:
    wanted = set(slugs)
    if len(wanted) > MAX_CLUSTERS:
        raise InvalidInputError(f"Choose at most {MAX_CLUSTERS} clusters")
    clusters = session.scalars(
        select(Cluster)
        .options(selectinload(Cluster.active_dataset))
        .where(Cluster.cluster_id.in_(wanted))
        .order_by(Cluster.cluster_id)
    ).all()
    if missing := wanted - {cluster.cluster_id for cluster in clusters}:
        raise NotFoundError(f"There is no cluster {min(missing)}")
    kinds = {cluster.active_dataset.kind for cluster in clusters if cluster.active_dataset}
    if len(kinds) > 1:
        raise InvalidInputError("Real and synthetic clusters cannot be combined")
    return {cluster.id: cluster for cluster in clusters}


def _resolve(session: Session, selection: Selection) -> _Resolved:
    level, metrics = _metrics(selection.metrics)
    if selection.node is not None and level is not MetricLevel.NODE:
        raise InvalidInputError("A node can only be chosen for node metrics")
    if level is MetricLevel.NODE and selection.node is None:
        raise InvalidInputError("Choose the node to show")
    if selection.start and selection.end and selection.start >= selection.end:
        raise InvalidInputError("The start must be before the end")
    if selection.start and selection.days:
        raise InvalidInputError("Give either a start or a number of days")

    clusters = _clusters(session, selection.cluster_ids)
    stored = repository.extent(session, list(clusters), level)
    if stored is None:
        return _Resolved(clusters, level, metrics, None, None, None)
    end = min(selection.end, stored.end) if selection.end else stored.end
    start = stored.start
    if selection.start:
        start = max(start, selection.start)
    elif selection.days:
        start = max(start, end - timedelta(days=selection.days))
    if start >= end:
        return _Resolved(clusters, level, metrics, None, None, stored.interval_seconds)
    return _Resolved(clusters, level, metrics, start, end, stored.interval_seconds)


def _axis(start: datetime, end: datetime, bucket_seconds: int) -> list[datetime]:
    first = int(start.timestamp()) // bucket_seconds * bucket_seconds
    last = end.timestamp()
    result = []
    while first < last:
        result.append(datetime.fromtimestamp(first, UTC))
        first += bucket_seconds
    return result


def history(session: Session, selection: Selection, max_points: int) -> MetricHistory:
    found = _resolve(session, selection)
    if found.start is None or found.end is None or found.interval_seconds is None:
        return MetricHistory(
            level=found.level,
            start=None,
            end=None,
            interval_seconds=found.interval_seconds,
            bucket_seconds=None,
            timestamps=[],
            series=[],
        )
    bucket = choose_bucket(found.end - found.start, found.interval_seconds, max_points)
    timestamps = _axis(found.start, found.end, bucket)
    position = {timestamp: index for index, timestamp in enumerate(timestamps)}

    result = []
    for name, metric, divisor, unit in found.metrics:
        query = repository.PointQuery(
            cluster_pks=list(found.clusters),
            level=found.level,
            metric=metric,
            divisor=divisor,
            start=found.start,
            end=found.end,
            node=selection.node,
        )
        series: dict[tuple[int, str], HistorySeries] = {}
        for key, values in repository.statistics(session, query).items():
            cluster = found.clusters[key[0]]
            if cluster.active_dataset is None:  # deleted between the queries
                continue
            average, minimum, maximum, latest = values
            series[key] = HistorySeries(
                cluster_id=cluster.cluster_id,
                display_name=cluster.display_name,
                kind="real" if cluster.active_dataset.kind == DatasetKind.REAL else "synthetic",
                metric=name,
                node=key[1] or None,
                unit=unit,
                average=[None] * len(timestamps),
                minimum=[None] * len(timestamps),
                maximum=[None] * len(timestamps),
                statistics=SeriesStatistics(
                    average=average, minimum=minimum, maximum=maximum, latest=latest
                ),
            )
        for cluster_pk, node, at, average, minimum, maximum in repository.buckets(
            session, query, bucket
        ):
            target = series.get((cluster_pk, node))
            index = position.get(at)
            if target is None or index is None:
                continue
            target.average[index] = average
            target.minimum[index] = minimum
            target.maximum[index] = maximum
        result += sorted(series.values(), key=lambda item: item.cluster_id)
    return MetricHistory(
        level=found.level,
        start=found.start,
        end=found.end,
        interval_seconds=found.interval_seconds,
        bucket_seconds=bucket,
        timestamps=timestamps,
        series=result,
    )


CSV_COLUMNS = (
    "timestamp",
    "cluster_id",
    "source",
    "metric_name",
    "node",
    "value",
    "unit",
    "quality",
)


def csv_text(value: str) -> str:
    """Spreadsheets run cells that start like a formula. Node names come from imported files."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@") else value


def csv_stream(rows: Iterable[Sequence[Any]]) -> Iterator[str]:
    """CSV text in portions, so that a long export needs little memory."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow(row)
        if buffer.tell() > 64 * 1024:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue()


def export_csv(session: Session, selection: Selection) -> Iterator[str]:
    """Single measurements as CSV. Invalid selections raise before the first line is sent."""
    if any("/" in name for name in selection.metrics):
        raise InvalidInputError("Only measured metrics can be exported")
    found = _resolve(session, selection)
    return csv_stream(_csv_rows(session, found, selection.node))


def _csv_rows(session: Session, found: _Resolved, node: str | None) -> Iterator[Sequence[Any]]:
    yield CSV_COLUMNS
    if found.start and found.end:
        names = [metric for _, metric, _, _ in found.metrics]
        rows = repository.export_rows(
            session, list(found.clusters), found.level, names, found.start, found.end, node
        )
        for cluster_pk, metric, row_node, at, value, suspect in rows:
            cluster = found.clusters[cluster_pk]
            yield (
                at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                cluster.cluster_id,
                cluster.active_dataset.kind if cluster.active_dataset else "",
                metric,
                csv_text(row_node),
                value,
                CATALOG[metric].unit,
                "suspect" if suspect else "valid",
            )


def nodes(session: Session, cluster: Cluster) -> list[NodeState]:
    """Every node with its newest values, control-plane nodes first, then infra, workers, others."""
    rows = repository.latest_node_values(session, cluster.id)
    if not rows:
        return []
    newest = max(row[3] for row in rows)
    result = []
    for name in dict.fromkeys(row[0] for row in rows):
        # A node that changed its role has series of both; the newest measurement tells the current.
        own = sorted((row for row in rows if row[0] == name), key=lambda row: row[3])
        last_seen = own[-1][3]
        role = own[-1][1]
        own = [row for row in own if row[1] == role]
        values = {row[2]: row[4] for row in own if last_seen - row[3] <= MAX_LAG}
        ready = values.get("node_ready")
        state = NodeState(
            node=name, role=role, status="unknown", last_seen=last_seen, values=values
        )
        if newest - last_seen > REMOVED_AFTER:
            state.status = "removed"
        elif ready is not None:
            state.status = "ready" if ready >= 1 else "not_ready"
            if state.status == "not_ready":
                # It reports no usage now; an older value would look current.
                at = next(row[3] for row in own if row[2] == "node_ready")
                state.values = {row[2]: row[4] for row in own if row[3] >= at}
        result.append(state)
    return sorted(result, key=lambda state: (NODE_ROLES.index(state.role), state.node))
