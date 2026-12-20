from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion import importer, reader
from app.ingestion.importer import ImportSummary, import_folder
from app.models import (
    Cluster,
    ClusterMetric,
    DataQualityResult,
    ImportBatch,
    MetricSeries,
    NodeMetric,
)
from tests.factories import START, record, write_batch

pytestmark = pytest.mark.integration


class Source:
    """A cluster that reads from a folder."""

    def __init__(self, engine: Engine, settings: Settings, session: Session, slug: str) -> None:
        self.folder = settings.import_dir / slug
        self.folder.mkdir()
        self._args = (engine, settings)
        cluster = Cluster(
            cluster_id=slug,
            display_name=slug,
            environment="NONPROD",
            source_type="local_folder",
            folder_path=str(self.folder),
        )
        session.add(cluster)
        session.commit()
        self.pk = cluster.id

    def run(self, **kwargs: Any) -> ImportSummary:
        options: dict[str, Any] = {"progress": lambda *_: None, "job_id": None} | kwargs
        return import_folder(*self._args, cluster_pk=self.pk, folder=self.folder, **options)


@pytest.fixture
def source(engine: Engine, settings: Settings, session: Session) -> Source:
    return Source(engine, settings, session, "real-01")


def stored(session: Session) -> list[float]:
    session.rollback()
    return list(session.scalars(select(ClusterMetric.value).order_by(ClusterMetric.timestamp)))


def batches(session: Session) -> dict[str, ImportBatch]:
    session.rollback()
    return {batch.batch_id: batch for batch in session.scalars(select(ImportBatch))}


def test_batch_is_imported_once(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [record(hour) for hour in range(5)])
    first, second = source.run(), source.run()
    assert (first.batches_imported, first.records_imported) == (1, 5)
    assert (second.batches_skipped, second.records_imported) == (1, 0)
    assert stored(session) == [100, 101, 102, 103, 104]
    batch = batches(session)["b1"]
    assert batch.started_at < batch.finished_at


def test_overlapping_batches_do_not_duplicate(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [record(0), record(1), record(1)])
    write_batch(source.folder, "b2", [record(1, value=999), record(2)])
    summary = source.run()
    assert (summary.records_imported, summary.records_duplicate) == (3, 2)
    assert stored(session) == [100, 101, 102]  # the first delivery wins


def test_invalid_lines_are_reported_and_the_rest_is_kept(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [*(record(hour) for hour in range(9)), "{broken"])
    summary = source.run()
    assert (summary.records_imported, summary.records_invalid) == (9, 1)
    samples = batches(session)["b1"].invalid_samples
    assert [(s["line"], s["reason"]) for s in samples] == [(10, "not valid JSON")]


def test_bad_batches_do_not_stop_the_others(source: Source, session: Session) -> None:
    folder = source.folder
    write_batch(folder, "a-checksum", [record()], file={"sha256": "0" * 64})
    write_batch(folder, "b-mostly-invalid", [record(0), record(1, value=-1)])
    write_batch(folder, "c-count", [record()], file={"record_count": 7})
    write_batch(folder, "d-synthetic", [record()], manifest={"source": "synthetic"})
    write_batch(folder, "e-other-cluster", [record()], manifest={"cluster_id": "real-02"})
    (folder / "manifests" / "f-broken.json").write_text("{")
    write_batch(folder, "z-good", [record(5)])
    summary = source.run()
    assert (summary.batches_imported, summary.batches_rejected) == (1, 6)
    assert stored(session) == [105]  # nothing of a rejected batch remains
    reasons = {name: batch.reason or "" for name, batch in batches(session).items()}
    for name, expected in {
        "a-checksum": "checksum",
        "b-mostly-invalid": "1 of 2 records are invalid",
        "c-count": "manifest says 7",
        "d-synthetic": "must not mix",
        "e-other-cluster": "real-02",
        "f-broken": "Invalid manifest",
    }.items():
        assert expected in reasons[name]


def test_rejected_batch_is_retried_only_on_request(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [record()])
    data = source.folder / "metrics/2026/06/01/b1.cluster.jsonl.gz"
    content = data.read_bytes()
    data.unlink()
    assert source.run().batches_rejected == 1
    data.write_bytes(content)
    assert source.run().batches_skipped == 1
    assert source.run(retry_rejected=True).batches_imported == 1
    assert [batch.status for batch in batches(session).values()] == ["imported"]


def test_reused_batch_id_is_rejected(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [record(0)])
    source.run()
    write_batch(source.folder, "b1", [record(0, value=1), record(1)])
    assert source.run().batches_rejected == 1
    assert stored(session) == [100]


def test_processed_manifests_are_not_read_again(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A collector folder grows by thousands of manifests a year."""
    for hour in range(3):
        write_batch(source.folder, f"b{hour}", [record(hour)])
    (source.folder / "metrics/2026/06/01/b2.cluster.jsonl.gz").unlink()
    assert source.run().batches_rejected == 1
    read: list[str] = []
    original = reader.read_manifest

    def counted(path: Path, folder: Path) -> bytes:
        read.append(path.stem)
        return original(path, folder)

    monkeypatch.setattr(importer, "read_manifest", counted)  # the name the importer calls
    write_batch(source.folder, "b3", [record(3)])
    summary = source.run()
    assert (summary.batches_imported, summary.batches_skipped) == (1, 3)
    assert read == ["b3"]


def test_unfinished_batch_is_ignored(source: Source, session: Session) -> None:
    manifest = write_batch(source.folder, "b1", [record()])
    manifest.rename(manifest.with_suffix(".json.tmp"))
    assert source.run() == ImportSummary()
    assert not batches(session)


def test_interrupted_batch_leaves_nothing(source: Source, session: Session) -> None:
    write_batch(source.folder, "b1", [record(0)])
    write_batch(source.folder, "b2", [record(1)])

    def stop(fraction: float, _message: str) -> None:
        if fraction >= 1:  # b2 is loaded but not committed
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        source.run(progress=stop)
    assert stored(session) == [100]
    source.run()
    assert stored(session) == [100, 101]


def test_quality_counts_missing_observations(source: Source, session: Session) -> None:
    # 24 hourly observations expected; hours 5 to 9 are missing for all metrics.
    present = [hour for hour in range(24) if not 5 <= hour <= 9]
    values = [record(hour) for hour in present]
    values[0]["quality"] = "suspect"
    write_batch(source.folder, "b1", values)
    nodes = [
        record(hour, metric_name="node_cpu_usage", value=1, labels={"node": node})
        # n2 joins later, n3 is removed; both are complete while they exist.
        for node, first, end in (("n1", 0, 48), ("n2", 12, 48), ("n3", 0, 20))
        for hour in range(first, end)
    ]
    two_days = {"period_end": (START + timedelta(days=2)).isoformat()}
    write_batch(source.folder, "b2", nodes, level="node", file=two_days)
    source.run()

    session.rollback()
    results = {r.level: r for r in session.scalars(select(DataQualityResult))}
    result = results["cluster"]
    assert (result.expected_records, result.actual_records) == (24, 19)
    assert (result.coverage_pct, result.suspect_records, result.gap_count) == (79.16, 1, 1)
    assert (result.gaps[0]["start"][11:13], result.gaps[0]["end"][11:13]) == ("04", "10")
    assert "cluster_cpu_usage" in result.missing_metrics
    assert "cluster_cpu_request" not in result.missing_metrics
    assert (results["node"].expected_records, results["node"].coverage_pct) == (104, 100)
    assert session.scalar(select(func.count()).select_from(NodeMetric)) == 104


def test_quality_ignores_history_the_source_no_longer_had(source: Source, session: Session) -> None:
    # The batch asks for a day before the first measurement (beyond the source's retention).
    earlier = {"period_start": (START - timedelta(days=1)).isoformat()}
    values = [record(hour) for hour in range(24) if hour != 12]
    write_batch(source.folder, "b1", values, file=earlier)
    source.run()
    session.rollback()
    result = session.scalars(
        select(DataQualityResult).where(DataQualityResult.level == "cluster")
    ).one()
    # From the first measurement on: 24 expected, hour 12 missing.
    assert (result.expected_records, result.actual_records) == (24, 23)


def test_quality_counts_a_new_cluster_metric_from_its_first_measurement(
    source: Source, session: Session
) -> None:
    # cluster_nodes_total is collected from hour 12 on, after the collector was updated.
    values = [record(hour) for hour in range(24)] + [
        record(hour, metric_name="cluster_nodes_total", unit="count", value=8)
        for hour in range(12, 24)
        if hour != 20
    ]
    write_batch(source.folder, "b1", values)
    source.run()
    session.rollback()
    result = session.scalars(
        select(DataQualityResult).where(DataQualityResult.level == "cluster")
    ).one()
    assert (result.expected_records, result.actual_records) == (24 + 12, 24 + 11)


def test_clusters_are_kept_apart(
    source: Source, engine: Engine, settings: Settings, session: Session
) -> None:
    other = Source(engine, settings, session, "real-02")
    write_batch(source.folder, "b1", [record(0)])
    foreign = record(0, cluster_id="real-02", value=7)
    write_batch(other.folder, "b1", [foreign], manifest={"cluster_id": "real-02"})
    source.run()
    other.run()
    session.rollback()
    rows = session.execute(
        select(MetricSeries.cluster_id, ClusterMetric.value, MetricSeries.dataset_id)
        .join(ClusterMetric, ClusterMetric.series_id == MetricSeries.id)
        .order_by(MetricSeries.cluster_id)
    ).all()
    assert [(row[0], row[1]) for row in rows] == [(source.pk, 100), (other.pk, 7)]
    assert rows[0][2] != rows[1][2]


def test_data_file_must_belong_to_the_cluster_folder(
    source: Source, engine: Engine, settings: Settings, session: Session
) -> None:
    other: Path = Source(engine, settings, session, "real-02").folder
    write_batch(other, "b1", [record()])
    write_batch(source.folder, "b1", [record()])
    data = source.folder / "metrics/2026/06/01/b1.cluster.jsonl.gz"
    data.unlink()
    data.symlink_to(other / "metrics/2026/06/01/b1.cluster.jsonl.gz")
    assert source.run().batches_rejected == 1
    assert stored(session) == []
