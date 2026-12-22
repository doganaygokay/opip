"""Hourly namespace totals (ADR 015): the same numbers as the raw points, written by the import and
by the filling of earlier hours, in any order and any number of times."""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, true, update
from sqlalchemy.orm import Session

from app.analytics.growth import consumption
from app.core.config import Settings
from app.ingestion import namespace_hours
from app.ingestion.importer import import_folder
from app.models import Cluster, Dataset, NamespaceHour
from app.repositories import growth as repository
from tests.factories import START, record, write_batch

pytestmark = pytest.mark.integration

STEP = timedelta(minutes=15)
DAYS = 3
MOMENTS = DAYS * 24 * 4
# Namespace, workload, replicas, CPU request per replica at moment i, moments measured.
WORKLOADS: list[tuple[str, str, int, Any, range]] = [
    ("shop-dev", "api", 2, lambda i: 0.10 + 0.01 * (i % 7), range(MOMENTS)),
    ("shop-dev", "jobs", 3, lambda i: 0.05 * (1 + i % 3), range(MOMENTS)),
    ("shop-test", "api", 1, lambda i: 0.25 + 0.02 * (i % 5), range(MOMENTS)),
    # An environment that exists for a while only: the group counts it from its first to its last
    # measurement, and leaves out the bucket where it lacks one.
    ("shop-uat", "api", 2, lambda i: 0.30 + 0.03 * (i % 4), range(100, 250)),
]
NAMESPACES = ("shop-dev", "shop-test", "shop-uat")
# Moments without a replica count of shop-dev/jobs: shop-dev is missing then, not lower.
GAPS = {9, 10, 200}
# The first batch ends in the middle of an hour; the second one delivers the rest of it.
SPLIT = 36 * 4 + 2


def moment(i: int) -> datetime:
    return START + i * STEP


def records(first: int, last: int) -> list[dict[str, Any]]:
    rows = []
    for namespace, name, replicas, cpu, measured in WORKLOADS:
        labels = {"namespace": namespace, "workload_kind": "Deployment", "workload_name": name}
        for i in range(first, last):
            if i not in measured:
                continue
            stamp = f"{moment(i):%Y-%m-%dT%H:%M:%SZ}"
            rows.append(
                record(
                    timestamp=stamp,
                    metric_name="container_cpu_request",
                    value=cpu(i),
                    unit="cores",
                    labels=labels | {"container": "main"},
                )
            )
            if not ((name == "jobs" and i in GAPS) or (namespace == "shop-uat" and i == 180)):
                rows.append(
                    record(
                        timestamp=stamp,
                        metric_name="workload_replicas",
                        value=replicas,
                        unit="count",
                        labels=labels,
                    )
                )
    return rows


def expected(bucket: timedelta) -> dict[tuple[str, datetime], float]:
    """By hand from the raw points: the total of each complete moment, averaged per bucket."""
    totals: dict[tuple[str, datetime], list[float]] = defaultdict(list)
    for i in range(MOMENTS):
        per_namespace: dict[str, float] = defaultdict(float)
        for namespace, _, replicas, cpu, measured in WORKLOADS:
            if i in measured:
                per_namespace[namespace] += cpu(i) * replicas
        for namespace, total in per_namespace.items():
            if (namespace == "shop-dev" and i in GAPS) or (namespace == "shop-uat" and i == 180):
                continue
            start = START + (moment(i) - START) // bucket * bucket
            totals[(namespace, start)].append(total)
    return {key: sum(values) / len(values) for key, values in totals.items()}


@pytest.fixture
def cluster(engine: Engine, settings: Settings, session: Session) -> Cluster:
    folder = settings.import_dir / "real-01"
    item = Cluster(
        cluster_id="real-01",
        display_name="Real",
        environment="TEST",
        source_type="local_folder",
        folder_path=str(folder),
    )
    session.add(item)
    session.commit()
    for batch, first, last in (("one", 0, SPLIT), ("two", SPLIT, MOMENTS)):
        period = {
            "interval_seconds": 900,
            "period_start": moment(first).isoformat(),
            "period_end": moment(last).isoformat(),
        }
        write_batch(folder, batch, records(first, last), level="workload", file=period)
    summary = import_folder(
        engine, settings, cluster_pk=item.id, folder=folder, job_id=None, progress=lambda *_: None
    )
    assert (summary.batches_imported, summary.records_invalid) == (2, 0)
    session.refresh(item)
    return item


def buckets(session: Session, cluster: Cluster, bucket: timedelta) -> dict[Any, float]:
    assert cluster.active_dataset_id is not None
    rows = repository.namespace_buckets(
        session,
        cluster_pk=cluster.id,
        dataset_pk=cluster.active_dataset_id,
        metric="container_cpu_request",
        start=START,
        end=START + timedelta(days=DAYS),
        bucket_seconds=int(bucket.total_seconds()),
        visible=true(),
    )
    return {(row.namespace, row.at): row.value for row in rows}


def stored(session: Session) -> list[tuple[Any, ...]]:
    rows = session.execute(
        select(
            NamespaceHour.metric_name,
            NamespaceHour.namespace,
            NamespaceHour.hour,
            NamespaceHour.total,
            NamespaceHour.moments,
            NamespaceHour.first_at,
            NamespaceHour.last_at,
        ).order_by(NamespaceHour.metric_name, NamespaceHour.namespace, NamespaceHour.hour)
    ).all()
    return [tuple(row) for row in rows]


def assert_same(got: list[tuple[Any, ...]], want: list[tuple[Any, ...]]) -> None:
    """Equal rows; totals equal up to the order in which the database added them up."""
    assert [row[:3] + row[4:] for row in got] == [row[:3] + row[4:] for row in want]
    assert [row[3] for row in got] == pytest.approx([row[3] for row in want], rel=1e-12)


@pytest.mark.parametrize("hours", [1, 2, 6])
def test_hourly_totals_give_the_averages_of_the_raw_moments(
    session: Session, cluster: Cluster, hours: int
) -> None:
    bucket = timedelta(hours=hours)
    want = expected(bucket)
    got = buckets(session, cluster, bucket)
    assert got.keys() == want.keys()
    for key, value in want.items():
        assert got[key] == pytest.approx(value, rel=1e-12), key


def test_an_hour_split_over_two_batches_counts_all_its_moments(
    session: Session, cluster: Cluster
) -> None:
    split_hour = START + timedelta(hours=36)
    row = session.execute(
        select(NamespaceHour.moments).where(
            NamespaceHour.namespace == "shop-test",
            NamespaceHour.metric_name == "container_cpu_request",
            NamespaceHour.hour == split_hour,
        )
    ).scalar_one()
    assert row == 4
    # Two of the four moments of hour 2 lack a replica count; hour 50 lacks one.
    dev = {
        hour: count
        for hour, count in session.execute(
            select(NamespaceHour.hour, NamespaceHour.moments).where(
                NamespaceHour.namespace == "shop-dev",
                NamespaceHour.metric_name == "container_cpu_request",
            )
        )
    }
    assert dev[START + timedelta(hours=2)] == 2
    assert dev[START + timedelta(hours=50)] == 3
    assert sum(dev.values()) == MOMENTS - len(GAPS)


def test_first_and_last_seen_are_the_exact_moments(session: Session, cluster: Cluster) -> None:
    assert cluster.active_dataset_id is not None
    seen = repository.namespaces_seen(
        session, cluster_pk=cluster.id, dataset_pk=cluster.active_dataset_id, visible=true()
    )
    last = moment(MOMENTS - 1)
    assert [(item.namespace, item.first, item.last) for item in seen] == [
        ("shop-dev", START, last),
        ("shop-test", START, last),
        ("shop-uat", moment(100), moment(249)),
    ]


def test_filling_earlier_hours_gives_what_the_import_wrote(
    engine: Engine, session: Session, cluster: Cluster, client: TestClient
) -> None:
    assert cluster.active_dataset_id is not None
    dataset_pk = cluster.active_dataset_id
    imported = stored(session)
    # As after the upgrade to 0009: no totals yet, everything before the next hour pending.
    pending = START + timedelta(days=DAYS)
    session.execute(text("DELETE FROM namespace_hours"))
    session.execute(
        update(Dataset)
        .where(Dataset.id == dataset_pk)
        .values(namespace_hours_pending_before=pending)
    )
    session.commit()

    assert namespace_hours.fill_next(engine) is True
    session.expire_all()
    assert repository.pending_before(session, dataset_pk) == pending - timedelta(days=1)
    view = client.get("/api/v1/growth/clusters/real-01/groups", params={"days": 7}).json()
    # Only the filled day counts, and the page says so.
    assert view["pending_before"].startswith(f"{pending - timedelta(days=1):%Y-%m-%dT%H}")
    assert view["period_start"].startswith(f"{pending - timedelta(days=1):%Y-%m-%dT%H}")

    steps = 1
    while namespace_hours.fill_next(engine):
        steps += 1
    assert steps == DAYS
    session.expire_all()
    assert repository.pending_before(session, dataset_pk) is None
    assert_same(stored(session), imported)

    # Safe to repeat: the same hours again change nothing.
    namespace_hours.refresh(
        session, cluster_pk=cluster.id, dataset_pk=dataset_pk, start=START, end=pending
    )
    session.commit()
    assert_same(stored(session), imported)
    view = client.get("/api/v1/growth/clusters/real-01/groups", params={"days": 7}).json()
    assert view["pending_before"] is None
    assert view["period_start"].startswith(f"{START:%Y-%m-%dT%H}")


def test_upgrade_marks_stored_workload_data_as_pending(
    engine: Engine, alembic_config: Config
) -> None:
    command.downgrade(alembic_config, "0008")
    newest = START + timedelta(days=2, minutes=50)
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO clusters (cluster_id, display_name, environment)
                VALUES ('old', 'Old', 'TEST');
                INSERT INTO datasets (uid, kind, name, cluster_id)
                SELECT gen_random_uuid(), 'real', 'D', id FROM clusters;
                INSERT INTO datasets (uid, kind, name)
                VALUES (gen_random_uuid(), 'synthetic', 'Without workloads');
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO data_quality_results (cluster_id, dataset_id, level, first_timestamp,
                    last_timestamp, interval_seconds, series_count, expected_records,
                    actual_records, suspect_records, gap_count, gaps, missing_metrics)
                SELECT c.id, d.id, level, :first, :newest, 900, 1, 1, 1, 0, 0, '[]', '{}'
                FROM clusters c JOIN datasets d ON d.cluster_id = c.id,
                     (VALUES ('workload'), ('cluster')) AS levels (level)
                """
            ),
            {"first": START, "newest": newest},
        )
    command.upgrade(alembic_config, "head")
    with Session(engine) as session:
        rows = session.execute(
            select(Dataset.name, Dataset.namespace_hours_pending_before).order_by(Dataset.name)
        ).all()
        assert [tuple(row) for row in rows] == [
            ("D", START + timedelta(days=2, hours=1)),
            ("Without workloads", None),
        ]
        assert session.scalar(select(func.count()).select_from(NamespaceHour)) == 0


@pytest.mark.parametrize("hours", [1, 2, 6])
def test_group_statistics_in_the_database_equal_the_reference_calculation(
    session: Session, cluster: Cluster, hours: int
) -> None:
    """The database adds up environments and takes percentiles like consumption.py does."""
    assert cluster.active_dataset_id is not None
    bucket = int(timedelta(hours=hours).total_seconds())
    metrics = ("container_cpu_request", "workload_replicas")
    got = {
        row.metric: row
        for row in repository.group_statistics(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,
            members=dict.fromkeys(NAMESPACES, "shop"),
            metrics=metrics,
            start=START,
            end=START + timedelta(days=DAYS),
            bucket_seconds=bucket,
            visible=true(),
        )
    }
    assert got.keys() == set(metrics)
    for metric in metrics:
        per_namespace: dict[str, dict[datetime, float]] = defaultdict(dict)
        for row in repository.namespace_buckets(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,
            metric=metric,
            start=START,
            end=START + timedelta(days=DAYS),
            bucket_seconds=bucket,
            visible=true(),
        ):
            per_namespace[row.namespace][row.at] = row.value
        want = consumption.summarise(consumption.group_totals(per_namespace), expected=1)
        result = got[metric]
        assert result.samples == want.samples
        for name in ("mean", "median", "p90", "p95", "maximum"):
            assert getattr(result, name) == pytest.approx(getattr(want, name), rel=1e-12), name
    # A moment without a replica count drops that moment only: each hour keeps its other moments.
    if hours == 1:
        assert got["container_cpu_request"].samples == DAYS * 24
