"""Namespace lifecycles (ADR 016): imported from namespace_created, safe to repeat, and the room for
more namespaces through the API, against hand calculations."""

from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.importer import import_folder
from app.models import Cluster, NamespaceLifecycle
from app.repositories import growth as repository
from tests.factories import START, record, write_batch
from tests.integration.conftest import GIB, at

pytestmark = pytest.mark.integration

API = "/api/v1/growth/clusters/real-01"
HOURS = 7 * 24
# Namespace, replicas, CPU and memory request per replica.
WORKLOADS = [
    ("shop-dev", 2, 0.5, 1 * GIB),
    ("shop-test", 1, 1.0, 2 * GIB),
    ("pay-dev", 1, 2.0, 4 * GIB),
]
# Namespace, creation time, hours in which the inventory lists it. empty-dev and new-dev have no
# pods; gone-dev is deleted after hour 47; new-dev is created during the inventory.
NAMESPACES: list[tuple[str, datetime, range]] = [
    ("shop-dev", at(-300), range(HOURS)),
    ("shop-test", at(-200), range(HOURS)),
    ("pay-dev", at(-100), range(HOURS)),
    ("gone-dev", at(-50), range(48)),
    ("empty-dev", at(-20), range(HOURS)),
    ("new-dev", START + timedelta(hours=72), range(72, HOURS)),
]
NEWEST = START + timedelta(hours=HOURS - 1)


def records(first: int, last: int) -> list[dict[str, Any]]:
    rows = []
    for hour in range(first, last):
        for namespace, replicas, cpu, memory in WORKLOADS:
            labels = {"namespace": namespace, "workload_kind": "Deployment", "workload_name": "api"}
            main = labels | {"container": "main"}
            rows += [
                record(hour, metric_name="container_cpu_request", value=cpu, labels=main),
                record(
                    hour,
                    metric_name="container_memory_request",
                    value=memory,
                    unit="bytes",
                    labels=main,
                ),
                record(
                    hour,
                    metric_name="workload_replicas",
                    value=replicas,
                    unit="count",
                    labels=labels,
                ),
            ]
        for namespace, created, hours in NAMESPACES:
            if hour in hours:
                rows.append(
                    record(
                        hour,
                        metric_name="namespace_created",
                        value=int(created.timestamp()),
                        unit="seconds",
                        labels={"namespace": namespace},
                    )
                )
    return rows


def totals() -> list[dict[str, Any]]:
    rows = []
    for hour in range(HOURS):
        for name, value, unit in (
            ("cluster_cpu_request", 320, "cores"),
            ("cluster_cpu_allocatable", 500, "cores"),
            ("cluster_memory_request", 100 * GIB, "bytes"),
            ("cluster_memory_allocatable", 200 * GIB, "bytes"),
            ("cluster_pods_running", 100, "count"),
            ("cluster_pods_max", 1000, "count"),
        ):
            rows.append(record(hour, metric_name=name, value=value, unit=unit))
    return rows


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
    # Two batches: a namespace seen in both gets one lifecycle that spans them.
    for batch, first, last in (("one", 0, 84), ("two", 84, HOURS)):
        period = {
            "period_start": (START + timedelta(hours=first)).isoformat(),
            "period_end": (START + timedelta(hours=last)).isoformat(),
        }
        write_batch(folder, batch, records(first, last), level="workload", file=period)
    write_batch(folder, "totals", totals(), file={"period_end": at(7).isoformat()})
    summary = import_folder(
        engine, settings, cluster_pk=item.id, folder=folder, job_id=None, progress=lambda *_: None
    )
    assert (summary.batches_imported, summary.records_invalid) == (3, 0)
    session.refresh(item)
    return item


def stored(session: Session) -> list[tuple[str, datetime, datetime, datetime]]:
    session.expire_all()
    return [
        (row.namespace, row.created_at, row.first_seen, row.last_seen)
        for row in session.scalars(
            select(NamespaceLifecycle).order_by(NamespaceLifecycle.namespace)
        )
    ]


def test_the_import_keeps_one_lifecycle_per_namespace_and_creation_time(
    cluster: Cluster, session: Session
) -> None:
    def hour(index: int) -> datetime:
        return START + timedelta(hours=index)

    expected = sorted(
        (name, created, hour(hours[0]), hour(hours[-1])) for name, created, hours in NAMESPACES
    )
    assert stored(session) == expected
    # Repeating the refresh over everything, in any order, changes nothing.
    assert cluster.active_dataset_id is not None
    for start, end in ((84, HOURS), (0, HOURS), (0, 84)):
        repository.refresh_lifecycles(
            session,
            cluster_pk=cluster.id,
            dataset_pk=cluster.active_dataset_id,
            start=hour(start),
            end=hour(end),
        )
    session.commit()
    assert stored(session) == expected


def test_rates_and_room_for_namespaces_through_the_api(
    client: TestClient, cluster: Cluster
) -> None:
    response = client.get(f"{API}/namespaces", params={"days": 7, "window_days": 90})
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["source"] == "inventory"
    assert view["inventory_newest"] == f"{NEWEST:%Y-%m-%dT%H:%M:%SZ}"
    # Five exist; gone-dev ended after hour 47.
    assert view["existing"] == 5
    closed = {item["namespace"]: item["closed"] for item in view["namespaces"]}
    assert closed == {
        "empty-dev": False,
        "gone-dev": True,
        "new-dev": False,
        "pay-dev": False,
        "shop-dev": False,
        "shop-test": False,
    }
    shop = next(item for item in view["namespaces"] if item["namespace"] == "shop-dev")
    assert (shop["group"], shop["environment"]) == ("shop", "dev")
    assert shop["age_days"] == pytest.approx(300 + (HOURS - 1) / 24)

    # 90 days back from the newest moment: gone-dev (-50), empty-dev (-20) and new-dev (+3); the
    # history starts 300 days back, so the window is covered. 3 / 90 a day.
    openings = {item["window_days"]: item for item in view["openings"]}
    assert (openings[90]["events"], openings[90]["covered_days"]) == (3, 90)
    assert openings[90]["per_day"] == pytest.approx(3 / 90)
    assert openings[90]["per_month"] == pytest.approx(3 / 90 * 365.25 / 12)
    # 365 days: all but shop-dev, which starts the history: 5 in 300 + 167/24 days.
    span = 300 + (HOURS - 1) / 24
    assert (openings[365]["events"], openings[365]["complete"]) == (5, False)
    assert openings[365]["covered_days"] == pytest.approx(span)
    # One closing in the 167 hours of the inventory; too short for 90 days, so it counts as zero.
    closings = {item["window_days"]: item for item in view["closings"]}
    assert closings[90]["events"] == 1
    assert closings[90]["covered_days"] == pytest.approx((HOURS - 1) / 24)
    assert view["closings_assumed"] is True
    assert view["closed_per_day"] == 0
    assert view["opened_per_day"] == pytest.approx(3 / 90)
    # Groups open with their first environment: gone, empty and new in 90 days.
    groups = {item["window_days"]: item for item in view["group_openings"]}
    assert groups[90]["events"] == 3

    # Per namespace, over the three with pods: CPU (1 + 1 + 2) / 3, memory (2 + 2 + 4) / 3 GiB,
    # pods (2 + 1 + 1) / 3. The two empty namespaces have no measurements and are not zero.
    per = view["per_namespace"]
    assert per["cpu_request"]["mean"] == pytest.approx(4 / 3)
    assert per["memory_request"]["mean"] == pytest.approx(8 / 3 * GIB)
    assert per["pods"]["mean"] == pytest.approx(4 / 3)
    assert (per["cpu_request"]["namespaces"], per["cpu_request"]["without_data"]) == (3, 2)

    rooms = {item["resource"]: item for item in view["rooms"]}
    # CPU: limit 400, 80 cores of room / (4/3) = 60 namespaces. 3/90 a day x 4/3 = 4/90 cores a
    # day: 400 on day 80 / (4/90) = 1800; 500 would be on day 4050, beyond the ten years looked at.
    assert (rooms["cpu_request"]["limit"], rooms["cpu_request"]["fits"]) == (400, 60)
    assert rooms["cpu_request"]["planning"]["day"] == 1800
    assert rooms["cpu_request"]["full"]["status"] == "beyond_horizon"
    # Memory: limit 160 GiB, 60 GiB / (8/3 GiB) = 22.5, 22 whole namespaces; 60 / (8/90) = 675.
    assert rooms["memory_request"]["fits"] == 22
    assert rooms["memory_request"]["planning"]["day"] == 675
    # Pods: limit 800, 700 / (4/3) = 525.
    assert rooms["pods"]["fits"] == 525
    assert view["fit"] == {
        "by_resource": {"cpu_request": 60, "memory_request": 22, "pods": 525},
        "namespaces": 22,
        "limited_by": "memory_request",
        "conditional": False,
    }


def test_the_groups_show_creation_times(client: TestClient, cluster: Cluster) -> None:
    view = client.get(f"{API}/groups", params={"days": 7}).json()
    by_name = {group["name"]: group for group in view["groups"]}
    # The empty namespaces are groups too, from the inventory.
    assert set(by_name) == {"empty", "gone", "new", "pay", "shop"}
    assert by_name["shop"]["created"] == f"{at(-300):%Y-%m-%dT%H:%M:%SZ}"
    created = {item["namespace"]: item["created"] for item in by_name["shop"]["environments"]}
    assert created == {
        "shop-dev": f"{at(-300):%Y-%m-%dT%H:%M:%SZ}",
        "shop-test": f"{at(-200):%Y-%m-%dT%H:%M:%SZ}",
    }
    assert by_name["empty"]["environments"][0]["first_observed"] is None
