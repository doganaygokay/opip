"""What the AWX playbook publishes is imported unchanged and complete.

The sample was published by ansible/collect.yml from a local Prometheus that holds a made-up
OpenShift cluster (scripts/test-collector.ps1). expected.json was calculated by hand from the
description of that cluster, without the queries. OPIP_AWX_SAMPLE points at a fresh run instead.
"""

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.catalog import CATALOG, LABELS
from app.ingestion.importer import import_folder
from app.models import Cluster, ClusterMetric, MetricSeries, NodeMetric, WorkloadMetric

pytestmark = pytest.mark.integration

SAMPLE = Path(os.environ.get("OPIP_AWX_SAMPLE") or Path(__file__).parents[1] / "data/awx-sample")
Key = tuple[str, tuple[str, ...], str]


def key(metric: str, labels: dict[str, str], timestamp: str) -> Key:
    return metric, tuple(labels.get(name, "") for name in LABELS), timestamp


def stored(session: Session) -> dict[Key, float]:
    values: dict[Key, float] = {}
    for table in (ClusterMetric, NodeMetric, WorkloadMetric):
        rows = session.execute(
            select(MetricSeries, table.timestamp, table.value).join(
                MetricSeries, MetricSeries.id == table.series_id
            )
        )
        for series, moment, value in rows:
            labels = {name: getattr(series, name) for name in LABELS}
            values[key(series.metric_name, labels, f"{moment:%Y-%m-%dT%H:%M:%SZ}")] = value
    return values


def test_published_files_import_as_calculated(
    engine: Engine, settings: Settings, session: Session
) -> None:
    expected: dict[str, Any] = json.loads((SAMPLE / "expected.json").read_text())
    slug = expected["cluster_id"]
    folder = settings.import_dir / slug
    shutil.copytree(SAMPLE / slug, folder)
    cluster = Cluster(
        cluster_id=slug,
        display_name="NONPROD-01",
        environment="NONPROD",
        source_type="local_folder",
        folder_path=str(folder),
    )
    session.add(cluster)
    session.commit()

    def run() -> Any:
        return import_folder(
            engine,
            settings,
            cluster_pk=cluster.id,
            folder=folder,
            job_id=None,
            progress=lambda *_: None,
        )

    summary = run()
    assert (summary.batches_imported, summary.batches_rejected) == (4, 0)
    assert (summary.records_invalid, summary.records_duplicate) == (0, 0)
    values = stored(session)
    wanted = {
        key(row["metric"], row["labels"], row["timestamp"]): row["value"]
        for row in expected["values"]
    }
    assert set(values) == set(wanted)
    wrong = {
        k: (values[k], v) for k, v in wanted.items() if values[k] != pytest.approx(v, abs=1e-6)
    }
    assert wrong == {}
    # Every metric of the contract is collected.
    assert {metric for metric, _, _ in values} == set(CATALOG)

    again = run()
    assert (again.batches_imported, again.batches_skipped, again.records_imported) == (0, 4, 0)
