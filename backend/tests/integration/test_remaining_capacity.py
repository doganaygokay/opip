"""Remaining group capacity (ADR 017) from imported data, against hand calculations.

Groups at the newest hour (requests per group, pods, namespaces):
- shop: shop-dev 2 x (0.5 core, 1 GiB), shop-test 1 x (1 core, 2 GiB): 2 cores, 4 GiB, 3 pods, 2
  namespaces. Oldest namespace 200 days old.
- pay: pay-dev 1 x (4 cores, 8 GiB), pay-test 1 x (2 cores, 4 GiB), pay-uat without pods: 6 cores,
  12 GiB, 2 pods, 3 namespaces. Oldest 100 days, uat 10 days: the group is 100 days old.
- new: new-dev 1 x (1 core, 2 GiB) and a sidecar without requests or limits, 5 days old: young.
- legacy: legacy-dev has pods but no creation time: unknown.
Usage is half the request, limits twice (none for the sidecar).
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.importer import import_folder
from app.models import Cluster
from app.services import growth
from tests.factories import START, record, write_batch
from tests.integration.conftest import GIB

pytestmark = pytest.mark.integration

HOURS = 72
NOW = START + timedelta(hours=HOURS)
# Namespace, replicas, CPU and memory request per replica; creation days before NOW or None.
WORKLOADS: list[tuple[str, int, float, float]] = [
    ("shop-dev", 2, 0.5, 1 * GIB),
    ("shop-test", 1, 1.0, 2 * GIB),
    ("pay-dev", 1, 4.0, 8 * GIB),
    ("pay-test", 1, 2.0, 4 * GIB),
    ("new-dev", 1, 1.0, 2 * GIB),
    ("legacy-dev", 1, 10.0, 20 * GIB),
]
CREATED: dict[str, float] = {
    "shop-dev": 200,
    "shop-test": 60,
    "pay-dev": 100,
    "pay-test": 50,
    "pay-uat": 10,
    "new-dev": 5,
}


def workload_records(cluster_id: str) -> list[dict[str, Any]]:
    rows = []

    def add(hour: int, metric: str, value: float, unit: str, labels: dict[str, str]) -> None:
        rows.append(
            record(
                hour,
                cluster_id=cluster_id,
                metric_name=metric,
                value=value,
                unit=unit,
                labels=labels,
            )
        )

    for hour in range(HOURS):
        for namespace, replicas, cpu, memory in WORKLOADS:
            own = {"namespace": namespace, "workload_kind": "Deployment", "workload_name": "api"}
            main = own | {"container": "main"}
            add(hour, "workload_replicas", replicas, "count", own)
            add(hour, "container_cpu_request", cpu, "cores", main)
            add(hour, "container_memory_request", memory, "bytes", main)
            add(hour, "container_cpu_usage", cpu / 2, "cores", main)
            add(hour, "container_memory_working_set", memory / 2, "bytes", main)
            add(hour, "container_cpu_limit", cpu * 2, "cores", main)
            add(hour, "container_memory_limit", memory * 2, "bytes", main)
            if namespace == "new-dev":
                sidecar = own | {"container": "sidecar"}
                add(hour, "container_cpu_usage", 0.0, "cores", sidecar)
                add(hour, "container_memory_working_set", 0.0, "bytes", sidecar)
        for namespace, days in CREATED.items():
            created = NOW - timedelta(days=days)
            add(
                hour,
                "namespace_created",
                int(created.timestamp()),
                "seconds",
                {"namespace": namespace},
            )
    return rows


def cluster_records(cluster_id: str, scale: float) -> list[dict[str, Any]]:
    rows = []
    for hour in range(HOURS):
        for name, value, unit in (
            ("cluster_cpu_allocatable", 100, "cores"),
            ("cluster_memory_allocatable", 200 * GIB, "bytes"),
            ("cluster_pods_max", 100, "count"),
            ("cluster_cpu_request", 40, "cores"),
            ("cluster_memory_request", 80 * GIB, "bytes"),
            ("cluster_pods_running", 50, "count"),
            ("cluster_cpu_usage", 20, "cores"),
            ("cluster_memory_working_set", 40 * GIB, "bytes"),
            ("cluster_cpu_limit", 60, "cores"),
            ("cluster_memory_limit", 120 * GIB, "bytes"),
        ):
            rows.append(
                record(
                    hour, cluster_id=cluster_id, metric_name=name, value=value * scale, unit=unit
                )
            )
    return rows


def add_cluster(
    engine: Engine, settings: Settings, session: Session, cluster_id: str, scale: float
) -> Cluster:
    folder = settings.import_dir / cluster_id
    item = Cluster(
        cluster_id=cluster_id,
        display_name=cluster_id,
        environment="TEST",
        source_type="local_folder",
        folder_path=str(folder),
    )
    session.add(item)
    session.commit()
    period = {"period_start": START.isoformat(), "period_end": NOW.isoformat()}
    own = {"cluster_id": cluster_id}
    write_batch(
        folder,
        "workloads",
        workload_records(cluster_id),
        level="workload",
        file=period,
        manifest=own,
    )
    write_batch(folder, "totals", cluster_records(cluster_id, scale), file=period, manifest=own)
    summary = import_folder(
        engine, settings, cluster_pk=item.id, folder=folder, job_id=None, progress=lambda *_: None
    )
    assert (summary.batches_imported, summary.records_invalid) == (2, 0)
    session.refresh(item)
    return item


@pytest.fixture
def clusters(engine: Engine, settings: Settings, session: Session) -> tuple[Cluster, Cluster]:
    # The second cluster has the same groups and twice the capacity and load.
    return (
        add_cluster(engine, settings, session, "real-01", 1),
        add_cluster(engine, settings, session, "real-02", 2),
    )


def calculate(session: Session, slug: str = "real-01", **settings: Any) -> Any:
    options: dict[str, Any] = {"maturity_days": 30, "window_days": 30, "safety_pct": 20.0}
    options |= settings
    return growth.remaining_capacity(session, slug, now=NOW, **options)


def scenario(view: Any, kind: str) -> Any:
    return next(item for item in view.scenarios if item.kind == kind)


def test_request_usage_and_limit_from_the_newest_hour(
    clusters: tuple[Cluster, Cluster], session: Session
) -> None:
    view = calculate(session)
    assert view.data_hour == START + timedelta(hours=HOURS - 1)
    assert (view.mature, view.young, view.unknown) == (2, 1, 1)
    assert view.unknown_groups == ["legacy"]
    assert [(group.name, group.namespaces) for group in view.young_groups] == [("new", 1)]
    assert view.namespaces_per_group == 2.5  # shop 2, pay 3 with its empty uat
    # Fewer days of data than the 30 asked for: the view says how many were used.
    assert view.used_days == 3

    request = scenario(view, "request")
    cpu, memory, pods = request.resources
    # Average (2 + 6) / 2 = 4 cores, (4 + 12) / 2 = 8 GiB, (3 + 2) / 2 = 2.5 pods.
    assert (cpu.average, memory.average, pods.average) == (4, 8 * GIB, 2.5)
    # new-dev uses 1 core, 2 GiB, 1 pod: it still needs 3, 6 GiB and 1.5.
    assert (cpu.extra, memory.extra, pods.extra) == (3, 6 * GIB, 1.5)
    # Budgets 80, 160 GiB, 80 minus the load 40, 80 GiB, 50.
    assert (cpu.remaining, memory.remaining, pods.remaining) == (37, 74 * GIB, 28.5)
    assert (cpu.fits, memory.fits, pods.fits) == (9, 9, 11)
    assert (request.groups, request.namespaces) == (9, 23)  # 9 x 2.5 = 22.5, half up
    assert request.limited_by == ["cpu", "memory"]

    usage = scenario(view, "usage")
    cpu, memory, pods = usage.resources
    # Averages 2 cores and 4 GiB; new-dev uses 0.5 and 1 GiB; load 20 and 40 GiB.
    assert (cpu.extra, cpu.remaining, cpu.fits) == (1.5, 58.5, 29)
    assert (memory.extra, memory.remaining, memory.fits) == (3 * GIB, 117 * GIB, 29)
    assert (usage.groups, usage.namespaces, usage.limited_by) == (11, 28, ["pods"])

    # The sidecar of new-dev has no limits: its group's limit is unknown, never zero.
    limit = scenario(view, "limit")
    assert limit.groups is None
    assert "undefined_limits:cpu" in limit.problems and "undefined_limits:memory" in limit.problems
    assert view.without_limits == 1


def test_the_maturity_threshold_and_the_period_are_independent(
    clusters: tuple[Cluster, Cluster], session: Session
) -> None:
    # 150 days: only shop is mature; pay is young and above the average, so it needs no CPU.
    strict = calculate(session, maturity_days=150)
    assert (strict.mature, strict.young, strict.window_days) == (1, 2, 30)
    request = scenario(strict, "request")
    cpu, memory, pods = request.resources
    assert (cpu.average, cpu.extra, cpu.fits) == (2, 1, 19)
    assert (memory.extra, memory.fits) == (2 * GIB, 19)
    # Pods: average 3; pay has 2 and new 1, so 1 + 2 more.
    assert (pods.extra, pods.fits) == (3, 9)
    assert (request.groups, request.namespaces) == (9, 18)

    # A shorter period changes neither the classification nor these constant averages.
    short = calculate(session, window_days=1)
    assert (short.mature, short.maturity_days) == (2, 30)
    assert short.period_start == short.period_end - timedelta(days=1)
    assert short.used_days == 1
    assert scenario(short, "request").groups == 9


def test_clusters_are_calculated_apart(clusters: tuple[Cluster, Cluster], session: Session) -> None:
    first = scenario(calculate(session, "real-01"), "request")
    second = scenario(calculate(session, "real-02"), "request")
    # Twice the capacity and load: budget 160, load 80, extra 3 -> 77 / 4 = 19.
    assert first.groups == 9
    assert second.resources[0].remaining == 160 - 80 - 3
    assert second.groups == 19


def test_without_a_safety_margin_more_fits(
    clusters: tuple[Cluster, Cluster], session: Session
) -> None:
    request = scenario(calculate(session, safety_pct=0.0), "request")
    # CPU 100 - 40 - 3 = 57 -> 14; memory 200 - 80 - 6 = 114 GiB -> 14; pods 48.5 / 2.5 -> 19.
    assert [item.fits for item in request.resources] == [14, 14, 19]
    assert request.groups == 14


def test_the_api_checks_the_settings_and_uses_the_defaults(
    clusters: tuple[Cluster, Cluster], client: TestClient
) -> None:
    api = "/api/v1/growth/clusters/real-01/remaining"
    answer = client.get(api)
    assert answer.status_code == 200
    body = answer.json()
    assert (body["maturity_days"], body["window_days"], body["safety_pct"]) == (30, 30, 20)
    assert client.get(api, params={"safety_pct": 0}).json()["safety_pct"] == 0
    for bad in ({"safety_pct": 100}, {"safety_pct": -1}, {"maturity_days": 0}, {"window_days": 0}):
        assert client.get(api, params=bad).status_code == 422, bad


def test_a_cluster_without_data_says_so(session: Session) -> None:
    session.add(
        Cluster(
            cluster_id="empty-01",
            display_name="Empty",
            environment="TEST",
            source_type="local_folder",
            folder_path="/data/incoming/empty-01",
        )
    )
    session.commit()
    view = calculate(session, "empty-01")
    assert view.problems == ["no_data"] and view.scenarios == []
