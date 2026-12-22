"""Imports the batches in a cluster folder. Each batch is one transaction."""

import hashlib
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, delete, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion import namespace_hours, quality
from app.ingestion.catalog import CATALOG, LABELS
from app.ingestion.contract import Manifest, ManifestFile
from app.ingestion.reader import (
    BatchRejectedError,
    InvalidRecordError,
    Record,
    RecordParser,
    SeriesKey,
    iter_lines,
    open_verified,
    parse_manifest,
    read_manifest,
)
from app.models import (
    POINT_TABLES,
    BatchStatus,
    Cluster,
    Dataset,
    DatasetKind,
    ImportBatch,
    ImportedFile,
    MetricLevel,
    MetricSeries,
)

logger = logging.getLogger(__name__)

CHUNK_SIZE = 20_000
MAX_SAMPLES = 20
SERIES_COLUMNS = (MetricSeries.metric_name, *(getattr(MetricSeries, label) for label in LABELS))

# Fraction done (0 to 1) and a message. May raise to stop the job between chunks.
Progress = Callable[[float, str], None]


@dataclass
class ImportSummary:
    batches_imported: int = 0
    batches_rejected: int = 0
    batches_skipped: int = 0
    records_imported: int = 0
    records_duplicate: int = 0
    records_invalid: int = 0

    def add(self, other: "ImportSummary") -> None:
        for name, value in asdict(other).items():
            setattr(self, name, getattr(self, name) + value)


@dataclass
class _Counts:
    read: int = 0
    imported: int = 0
    duplicate: int = 0
    invalid: int = 0
    samples: list[dict[str, Any]] = field(default_factory=list)


def import_folder(
    engine: Engine,
    settings: Settings,
    *,
    cluster_pk: int,
    folder: Path,
    job_id: UUID | None,
    progress: Progress,
    dataset_uid: UUID | None = None,
    retry_rejected: bool = False,
) -> ImportSummary:
    """Import every new batch in folder, which must already be a resolved, permitted path.

    dataset_uid is given for synthetic data only. A rejected batch does not stop the others.
    """
    importer = _Importer(engine, settings, cluster_pk, folder, job_id, dataset_uid)
    manifests = sorted((folder / "manifests").glob("*.json"))
    summary = ImportSummary()
    for index, path in enumerate(manifests):

        def report(fraction: float, index: int = index) -> None:
            progress(
                (index + fraction) / len(manifests),
                f"Importing {importer.slug}, batch {index + 1} of {len(manifests)}",
            )

        report(0)
        summary.add(importer.import_batch(path, report, retry_rejected))
    if summary.batches_imported:
        progress(1, f"Checking data quality of {importer.slug}")
        importer.finish()
    return summary


class _Importer:
    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        cluster_pk: int,
        folder: Path,
        job_id: UUID | None,
        dataset_uid: UUID | None,
    ) -> None:
        self._engine = engine
        self._settings = settings
        self._cluster_pk = cluster_pk
        self._folder = folder
        self._job_id = job_id
        self._dataset_uid = dataset_uid
        self._source = "synthetic" if dataset_uid else "ansible-awx"
        with Session(engine) as session, session.begin():
            self.slug = session.get_one(Cluster, cluster_pk).cluster_id
            self._dataset_pk = self._find_dataset(session)
            # When each batch was last processed. A collector folder grows by thousands of
            # manifests a year; one query instead of one per manifest.
            self._processed: dict[str, datetime] = {
                batch_id: finished
                for batch_id, finished in session.execute(
                    select(ImportBatch.batch_id, func.max(ImportBatch.finished_at))
                    .where(ImportBatch.cluster_id == cluster_pk)
                    .group_by(ImportBatch.batch_id)
                )
            }

    def _find_dataset(self, session: Session) -> int:
        if self._dataset_uid:
            return session.scalars(
                select(Dataset.id).where(
                    Dataset.uid == self._dataset_uid, Dataset.kind == DatasetKind.SYNTHETIC
                )
            ).one()
        session.execute(
            pg_insert(Dataset)
            .values(
                kind=DatasetKind.REAL,
                name=f"Collected data of {self.slug}",
                cluster_id=self._cluster_pk,
            )
            .on_conflict_do_nothing()
        )
        return session.scalars(
            select(Dataset.id).where(
                Dataset.cluster_id == self._cluster_pk, Dataset.kind == DatasetKind.REAL
            )
        ).one()

    def import_batch(
        self, path: Path, report: Callable[[float], None], retry_rejected: bool
    ) -> ImportSummary:
        started_at = datetime.now(UTC)
        # The file name identifies the batch in the history even if its content is unreadable.
        batch_id = path.stem[:200].encode("utf-8", "replace").decode()
        if self._unchanged(path, batch_id) and not retry_rejected:
            return ImportSummary(batches_skipped=1)
        digest = ""
        counts = _Counts()
        try:
            raw = read_manifest(path, self._folder)
            digest = hashlib.sha256(raw).hexdigest()
            previous = self._status_of(batch_id, digest)
            if previous == BatchStatus.IMPORTED or (previous and not retry_rejected):
                return ImportSummary(batches_skipped=1)
            manifest = parse_manifest(raw)
            self._check_manifest(manifest, path)
            with Session(self._engine) as session, session.begin():
                self._load(session, manifest, digest, started_at, counts, report)
        except BatchRejectedError as error:
            self._record_rejection(batch_id, digest, str(error), started_at, counts)
            logger.warning(
                "batch_rejected",
                extra={"cluster": self.slug, "batch": batch_id, "reason": str(error)},
            )
            return ImportSummary(batches_rejected=1)
        return ImportSummary(
            batches_imported=1,
            records_imported=counts.imported,
            records_duplicate=counts.duplicate,
            records_invalid=counts.invalid,
        )

    def finish(self) -> None:
        with Session(self._engine) as session, session.begin():
            quality.recalculate(session, cluster_pk=self._cluster_pk, dataset_pk=self._dataset_pk)
            session.execute(
                update(Cluster)
                .where(Cluster.id == self._cluster_pk)
                .values(active_dataset_id=self._dataset_pk)
            )

    def _unchanged(self, path: Path, batch_id: str) -> bool:
        """Processed before and not written since, so reading it again would change nothing."""
        processed = self._processed.get(batch_id)
        try:
            return processed is not None and path.stat().st_mtime < processed.timestamp()
        except OSError:
            return False

    def _status_of(self, batch_id: str, digest: str) -> str | None:
        with Session(self._engine) as session:
            return session.scalar(
                select(ImportBatch.status).where(
                    ImportBatch.cluster_id == self._cluster_pk,
                    ImportBatch.batch_id == batch_id,
                    ImportBatch.manifest_sha256 == digest,
                )
            )

    def _check_manifest(self, manifest: Manifest, path: Path) -> None:
        if manifest.batch_id != path.stem:
            raise BatchRejectedError("batch_id differs from the manifest file name")
        if manifest.cluster_id != self.slug:
            raise BatchRejectedError(
                f"The batch belongs to cluster {manifest.cluster_id}, not {self.slug}"
            )
        if manifest.source != self._source:
            raise BatchRejectedError(
                f"Source {manifest.source} is not allowed for this cluster: "
                "synthetic and real data must not mix"
            )
        if manifest.dataset_id != (str(self._dataset_uid) if self._dataset_uid else None):
            raise BatchRejectedError("dataset_id does not match the dataset being imported")
        with Session(self._engine) as session:
            reused = session.scalars(
                select(ImportBatch.id)
                .where(
                    ImportBatch.cluster_id == self._cluster_pk,
                    ImportBatch.batch_id == manifest.batch_id,
                    ImportBatch.status == BatchStatus.IMPORTED,
                )
                .limit(1)
            ).first()
        if reused:
            raise BatchRejectedError("Different content was already imported with this batch_id")

    def _load(
        self,
        session: Session,
        manifest: Manifest,
        digest: str,
        started_at: datetime,
        counts: _Counts,
        report: Callable[[float], None],
    ) -> None:
        # A successful retry replaces the earlier rejection of the same manifest.
        session.execute(
            delete(ImportBatch).where(
                ImportBatch.cluster_id == self._cluster_pk,
                ImportBatch.batch_id == manifest.batch_id,
                ImportBatch.manifest_sha256 == digest,
            )
        )
        batch = ImportBatch(
            cluster_id=self._cluster_pk,
            dataset_id=self._dataset_pk,
            job_id=self._job_id,
            batch_id=manifest.batch_id,
            manifest_sha256=digest,
            status=BatchStatus.IMPORTED,
            started_at=started_at,
            files=[
                ImportedFile(
                    path=entry.path,
                    level=entry.level,
                    sha256=entry.sha256,
                    size_bytes=entry.bytes,
                    interval_seconds=entry.interval_seconds,
                    period_start=entry.period_start,
                    period_end=entry.period_end,
                )
                for entry in manifest.files
            ],
        )
        session.add(batch)
        session.flush()
        session.execute(
            text(
                "CREATE TEMP TABLE staging (timestamp timestamptz, value float8,"
                " series_id int4, suspect bool) ON COMMIT DROP"
            )
        )
        session.execute(text("SET LOCAL work_mem = '64MB'"))  # sorts a file without using the disk
        series_ids = self._known_series(session)
        for entry in manifest.files:
            self._load_file(session, entry, batch.id, series_ids, counts)
            report(counts.read / max(manifest.record_count, 1))
        workload = [entry for entry in manifest.files if entry.level is MetricLevel.WORKLOAD]
        if workload:
            namespace_hours.refresh(
                session,
                cluster_pk=self._cluster_pk,
                dataset_pk=self._dataset_pk,
                start=min(entry.period_start for entry in workload),
                end=max(entry.period_end for entry in workload),
            )
        if counts.invalid > counts.read * self._settings.import_max_invalid_ratio:
            raise BatchRejectedError(f"{counts.invalid} of {counts.read} records are invalid")

        batch.finished_at = datetime.now(UTC)  # now() would be the start of the transaction
        batch.records_read = counts.read
        batch.records_imported = counts.imported
        batch.records_duplicate = counts.duplicate
        batch.records_invalid = counts.invalid
        batch.invalid_samples = counts.samples

    def _load_file(
        self,
        session: Session,
        entry: ManifestFile,
        batch_pk: int,
        series_ids: dict[SeriesKey, int],
        counts: _Counts,
    ) -> None:
        settings = self._settings
        parser = RecordParser(self.slug, entry, datetime.now(UTC))
        chunk: list[Record] = []
        lines = invalid = 0
        with open_verified(entry, self._folder, settings.import_max_file_bytes) as handle:
            for line in iter_lines(handle, entry.path, settings.import_max_uncompressed_bytes):
                lines += 1
                try:
                    chunk.append(parser.parse(line))
                except InvalidRecordError as error:
                    invalid += 1
                    if len(counts.samples) < MAX_SAMPLES:
                        counts.samples.append(
                            {"file": entry.path, "line": lines, "reason": str(error)}
                        )
                if len(chunk) >= CHUNK_SIZE:
                    self._stage(session, chunk, series_ids)
                    chunk.clear()
        self._stage(session, chunk, series_ids)
        counts.read += lines
        counts.invalid += invalid
        if lines != entry.record_count:
            raise BatchRejectedError(
                f"{entry.path}: has {lines} records, the manifest says {entry.record_count}"
            )

        table = POINT_TABLES[entry.level].__tablename__
        # Without statistics the database may read the whole table to find duplicates.
        session.execute(text("ANALYZE staging"))
        # Sorted, so that the points of one series end up next to each other on disk. Duplicates are
        # left out first: ON CONFLICT DO NOTHING has the same result and takes seven times as long.
        # One import per dataset runs at a time, and the primary key would stop a second one.
        inserted = session.execute(
            text(
                f"INSERT INTO {table} (timestamp, value, series_id, batch_id, suspect)"  # noqa: S608
                " SELECT DISTINCT ON (series_id, timestamp)"
                " timestamp, value, series_id, :batch, suspect FROM staging"
                f" WHERE NOT EXISTS (SELECT 1 FROM {table} stored"
                " WHERE stored.series_id = staging.series_id"
                " AND stored.timestamp = staging.timestamp)"
                " ORDER BY series_id, timestamp"
            ),
            {"batch": batch_pk},
        ).rowcount  # type: ignore[attr-defined]
        session.execute(text("TRUNCATE staging"))
        counts.imported += inserted
        counts.duplicate += lines - invalid - inserted

    def _known_series(self, session: Session) -> dict[SeriesKey, int]:
        rows = session.execute(
            select(MetricSeries.id, *SERIES_COLUMNS).where(
                MetricSeries.cluster_id == self._cluster_pk,
                MetricSeries.dataset_id == self._dataset_pk,
            )
        )
        return {tuple(row[1:]): row[0] for row in rows}

    def _stage(
        self, session: Session, records: list[Record], series_ids: dict[SeriesKey, int]
    ) -> None:
        if not records:
            return
        new = {record.series for record in records if record.series not in series_ids}
        if new:
            rows = session.execute(
                insert(MetricSeries).returning(MetricSeries.id, *SERIES_COLUMNS),
                [
                    {
                        "dataset_id": self._dataset_pk,
                        "cluster_id": self._cluster_pk,
                        "level": CATALOG[key[0]].level,
                        "metric_name": key[0],
                        **dict(zip(LABELS, key[1:], strict=True)),
                    }
                    for key in sorted(new)
                ],
            )
            series_ids.update({tuple(row[1:]): row[0] for row in rows})
        connection: Any = session.connection().connection.driver_connection
        with (
            connection.cursor() as cursor,
            cursor.copy("COPY staging (timestamp, value, series_id, suspect) FROM STDIN") as copy,
        ):
            for record in records:
                copy.write_row(
                    (record.timestamp, record.value, series_ids[record.series], record.suspect)
                )

    def _record_rejection(
        self, batch_id: str, digest: str, reason: str, started_at: datetime, counts: _Counts
    ) -> None:
        key = {"cluster_id": self._cluster_pk, "batch_id": batch_id, "manifest_sha256": digest}
        values = {
            "dataset_id": self._dataset_pk,
            "job_id": self._job_id,
            "status": BatchStatus.REJECTED,
            "reason": reason,
            "records_read": counts.read,
            "records_invalid": counts.invalid,
            "invalid_samples": counts.samples,
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        with Session(self._engine) as session, session.begin():
            session.execute(
                pg_insert(ImportBatch)
                .values(**key, **values)
                .on_conflict_do_update(index_elements=list(key), set_=values)
            )
