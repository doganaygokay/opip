"""Application groups, scenarios and EgressIP pools through the API, against hand calculations."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.importer import import_folder
from app.models import AuditEvent, Cluster
from app.services.growth import DAYS_PER_MONTH
from tests.factories import START, record, write_batch
from tests.integration.conftest import GIB, at

pytestmark = pytest.mark.integration

API = "/api/v1/growth/clusters/real-01"
POOLS = "/api/v1/network/pools"
HOURS = 7 * 24
# Namespace, workload, replicas, CPU request per replica, first hour.
WORKLOADS = [
    ("payment-api-dev", "api", 2, 0.4, 0),
    ("payment-api-dev", "worker", 3, 0.2, 0),
    ("payment-api-test", "api", 1, 0.5, 72),
    ("ledger-uat", "books", 1, 1.0, 0),
    ("tools", "box", 1, 0.1, 0),
]


def workload_records() -> list[dict[str, Any]]:
    records = []
    for namespace, name, replicas, cpu, first in WORKLOADS:
        labels = {"namespace": namespace, "workload_kind": "Deployment", "workload_name": name}
        for hour in range(first, HOURS):
            records.append(
                record(
                    hour,
                    metric_name="container_cpu_request",
                    value=cpu,
                    unit="cores",
                    labels=labels | {"container": "main"},
                )
            )
            # One replica count is missing: that hour of the namespace is missing, not zero.
            if not (namespace == "ledger-uat" and hour == 5):
                records.append(
                    record(
                        hour,
                        metric_name="workload_replicas",
                        value=replicas,
                        unit="count",
                        labels=labels,
                    )
                )
    return records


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
    period = {"period_end": at(7).isoformat()}
    write_batch(folder, "workloads", workload_records(), level="workload", file=period)
    totals = []
    for hour in range(HOURS):
        for name, value, unit in (
            ("cluster_cpu_request", 320, "cores"),
            ("cluster_cpu_allocatable", 500, "cores"),
            ("cluster_memory_request", 100 * GIB, "bytes"),
            ("cluster_memory_allocatable", 200 * GIB, "bytes"),
        ):
            totals.append(record(hour, metric_name=name, value=value, unit=unit))
    write_batch(folder, "totals", totals, file=period)
    summary = import_folder(
        engine, settings, cluster_pk=item.id, folder=folder, job_id=None, progress=lambda *_: None
    )
    assert (summary.batches_imported, summary.records_invalid) == (2, 0)
    return item


def test_groups_add_environments_at_each_hour_then_take_statistics(
    client: TestClient, cluster: Cluster
) -> None:
    view = client.get(f"{API}/groups", params={"days": 7}).json()
    assert view["partial"] is False
    assert view["dataset"]["kind"] == "real"
    assert [group["name"] for group in view["groups"]] == ["ledger", "payment-api"]
    assert view["unmatched"] == ["tools"]
    payment = view["groups"][1]
    assert [item["environment"] for item in payment["environments"]] == ["dev", "test"]
    cpu = payment["consumption"]["cpu_request"]
    # 2 x 0.4 + 3 x 0.2 = 1.4 cores; 0.5 more once the test environment exists from hour 72.
    assert cpu["mean"] == pytest.approx((72 * 1.4 + 96 * 1.9) / HOURS)
    assert cpu["maximum"] == pytest.approx(1.9)
    assert (cpu["samples"], cpu["coverage"]) == (HOURS, 1.0)
    assert payment["consumption"]["pods"]["maximum"] == pytest.approx(6)
    ledger = view["groups"][0]["consumption"]["cpu_request"]
    assert ledger["samples"] == HOURS - 1
    assert ledger["coverage"] == pytest.approx((HOURS - 1) / HOURS)
    # Equal weight: the mean of the two group means.
    typical = view["typical"]["cpu_request"]
    assert typical["mean"] == pytest.approx((cpu["mean"] + ledger["mean"]) / 2)
    # What existed on the first day is not new; the test environment is a later expansion.
    assert view["observed_since"].startswith(f"{START:%Y-%m-%d}")
    assert view["openings"] == [
        {
            "group": "payment-api",
            "environment": "test",
            "kind": "expanded",
            "at": f"{START + timedelta(hours=72):%Y-%m-%dT%H:%M:%SZ}",
        }
    ]
    assert view["environments_per_group"] == pytest.approx(1.5)

    dev = client.get(f"{API}/groups", params={"days": 7, "environment": "dev"}).json()
    assert [group["name"] for group in dev["groups"]] == ["payment-api"]
    assert dev["groups"][0]["consumption"]["cpu_request"]["maximum"] == pytest.approx(1.4)
    text = client.get(f"{API}/groups.csv", params={"days": 7}).text
    assert text.splitlines()[0].startswith("cluster_id,group,environments,metric")
    assert "payment-api,payment-api-dev payment-api-test,cpu_request" in text


def test_a_manual_mapping_wins_and_is_audited(
    client: TestClient, cluster: Cluster, session: Session
) -> None:
    saved = client.put(
        f"{API}/mappings", json={"namespace": "tools", "group_name": "ledger", "environment": "dev"}
    )
    assert saved.status_code == 200, saved.text
    view = client.get(f"{API}/groups").json()
    ledger = view["groups"][0]
    assert [(item["namespace"], item["source"]) for item in ledger["environments"]] == [
        ("tools", "manual"),
        ("ledger-uat", "suffix"),
    ]
    assert view["unmatched"] == []
    actions = session.scalars(select(AuditEvent.action)).all()
    assert "group_mapping_saved" in actions
    assert client.delete(f"{API}/mappings/tools").status_code == 204
    assert client.get(f"{API}/groups").json()["unmatched"] == ["tools"]


def test_the_scenario_of_the_request_through_the_api(client: TestClient, cluster: Cluster) -> None:
    response = client.post(
        f"{API}/scenario",
        json={
            "horizon_days": 365,
            "lead_days": 15,
            "threshold_pct": 80,
            "per_group": {"cpu_request": 4, "memory_request": 10 * GIB, "pods": None},
            "cases": [{"name": "base", "new_groups_per_month": 0.5 * DAYS_PER_MONTH}],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["origin"].startswith(f"{at(7) - timedelta(hours=1):%Y-%m-%dT%H}")
    cpu = next(item for item in result["resources"] if item["resource"] == "cpu_request")
    base = cpu["cases"][0]
    assert base["change_per_day"] == pytest.approx(2)
    assert base["planning"]["day"] == 40
    assert base["planning"]["request_by_day"] == 25
    assert base["planning"]["overdue"] is False
    assert {item["pct"]: item["day"] for item in base["crossings"]}[100] == 90
    # Memory: (160 - 100) / 10 = 6 groups, fewer than the 20 of the CPU; pods are not measured.
    assert result["fit"]["by_resource"] == {"cpu_request": 20, "memory_request": 6}
    assert (result["fit"]["groups"], result["fit"]["limited_by"]) == (6, "memory_request")
    assert result["fit"]["conditional"] is True
    assert result["first_bottleneck"] == {"base": "memory_request"}
    usage = next(item for item in result["resources"] if item["resource"] == "cpu_usage")
    assert (usage["kind"], usage["cases"]) == ("usage", [])


def pool(**changes: Any) -> dict[str, Any]:
    return {
        "name": "egress-a",
        "network_zone": "zone-1",
        "clusters": ["real-01"],
        "planning_pct": 90,
        "lead_days": 14,
        "addresses": {
            "cidrs": ["192.0.2.0/24"],
            "ranges": ["192.0.2.10-192.0.2.69", "192.0.2.60-192.0.2.109"],
            "reserved": ["192.0.2.10-192.0.2.19"],
            "valid_from": f"{START - timedelta(days=60):%Y-%m-%dT%H:%M:%SZ}",
        },
    } | changes


def addresses(first: int, count: int) -> list[str]:
    return [f"192.0.2.{item}" for item in range(first, first + count)]


def test_a_pool_of_the_request_through_the_api(
    client: TestClient, cluster: Cluster, session: Session
) -> None:
    created = client.post(POOLS, json=pool())
    assert created.status_code == 201, created.text
    pool_id = created.json()["id"]
    assert created.json()["versions"][0]["capacity"] == "90"
    before = addresses(20, 58)
    after = sorted(set(before[6:]) | set(addresses(78, 18)))
    for day, items in ((0, before), (30, after)):
        saved = client.post(
            f"{POOLS}/{pool_id}/snapshots",
            json={
                "cluster_id": "real-01",
                "taken_at": f"{START + timedelta(days=day):%Y-%m-%dT%H:%M:%SZ}",
                "requested": items,
                "assigned": dict.fromkeys(items, "worker-0"),
            },
        )
        assert saved.status_code == 200, saved.text
    result = client.get(f"{POOLS}/{pool_id}/forecast").json()
    assert result["occupancy"]["capacity"] == "90"
    assert result["occupancy"]["occupied"] == 70
    assert (result["flow"]["given"], result["flow"]["returned"]) == (18, 6)
    direct = result["cases"][0]
    assert direct["source"] == "snapshots"
    assert direct["net_per_day"] == pytest.approx(0.4)
    assert {item["pct"]: item["day"] for item in direct["crossings"]} == {
        70: 0,
        80: 5,
        90: 28,
        100: 50,
    }
    assert direct["crossings"][0]["status"] == "exceeded"
    assert direct["planning"]["day"] == 28
    assert direct["planning"]["request_by_day"] == 14
    # Compared with the rate from groups, never added to it.
    compared = client.get(
        f"{POOLS}/{pool_id}/forecast",
        params={"new_groups_per_month": DAYS_PER_MONTH, "ips_per_new_group": 0.5},
    ).json()
    assert [item["name"] for item in compared["cases"]] == ["direct", "groups"]
    assert compared["cases"][1]["net_per_day"] == pytest.approx(0.5)
    assert compared["cases"][0]["net_per_day"] == pytest.approx(0.4)
    actions = session.scalars(select(AuditEvent.action)).all()
    assert {"ip_pool_created", "ip_snapshot_saved"} <= set(actions)


def test_pool_definitions_are_checked_and_versioned(client: TestClient, cluster: Cluster) -> None:
    outside = pool(addresses={"cidrs": ["192.0.2.0/24"], "ranges": ["198.51.100.1-198.51.100.9"]})
    assert client.post(POOLS, json=outside).status_code == 422
    assert "outside" in client.post(POOLS, json=outside).json()["detail"]
    first = client.post(POOLS, json=pool())
    assert first.status_code == 201, first.text
    pool_id = first.json()["id"]
    overlapping = pool(name="egress-b", addresses={"ranges": ["192.0.2.100-192.0.2.120"]})
    assert "egress-a" in client.post(POOLS, json=overlapping).json()["detail"]
    elsewhere = overlapping | {"network_zone": "zone-2"}
    assert client.post(POOLS, json=elsewhere).status_code == 201
    unknown = pool(name="egress-c", network_zone="zone-3", clusters=["nowhere"])
    assert "nowhere" in client.post(POOLS, json=unknown).json()["detail"]

    grown = pool()
    grown["addresses"] = grown["addresses"] | {
        "ranges": ["192.0.2.10-192.0.2.119"],
        "valid_from": f"{START + timedelta(days=10):%Y-%m-%dT%H:%M:%SZ}",
    }
    versions = client.put(f"{POOLS}/{pool_id}", json=grown).json()["versions"]
    assert [item["capacity"] for item in versions] == ["90", "100"]
    # The same addresses again are no new version.
    assert len(client.put(f"{POOLS}/{pool_id}", json=grown).json()["versions"]) == 2


def test_csv_snapshots_are_safe_to_import_again(client: TestClient, cluster: Cluster) -> None:
    pool_id = client.post(POOLS, json=pool()).json()["id"]
    moment = f"{START:%Y-%m-%dT%H:%M:%SZ}"
    text = "\n".join(
        [
            "cluster_id,taken_at,address,state,node",
            f"real-01,{moment},192.0.2.30,requested,",
            f"real-01,{moment},192.0.2.30,assigned,worker-1",
            f"real-01,{moment},192.0.2.31,requested,",
        ]
    )
    for _ in range(2):
        stored = client.post(f"{POOLS}/{pool_id}/snapshots/csv", json={"text": text})
        assert stored.status_code == 200, stored.text
    listed = client.get(f"{POOLS}/{pool_id}/snapshots").json()
    assert [(item["requested"], item["assigned"], item["source"]) for item in listed] == [
        (2, 1, "csv")
    ]
    result = client.get(f"{POOLS}/{pool_id}/forecast").json()
    assert result["occupancy"]["requested_not_assigned"] == 1
    # One snapshot gives no rate: the result says so instead of inventing one.
    assert result["cases"][0]["source"] == "none"
    assert result["cases"][0]["crossings"][0]["status"] == "no_data"
    bad = client.post(f"{POOLS}/{pool_id}/snapshots/csv", json={"text": "real-01,yesterday,x,y"})
    assert bad.status_code == 422


def test_a_pool_never_mixes_synthetic_and_real_clusters(
    client: TestClient, cluster: Cluster, session: Session
) -> None:
    session.add(Cluster(cluster_id="synthetic-01", display_name="S", environment="TEST"))
    session.commit()
    mixed = pool(clusters=["real-01", "synthetic-01"])
    assert "synthetic" in client.post(POOLS, json=mixed).json()["detail"]


def test_without_an_inventory_room_comes_from_the_namespaces_seen(
    client: TestClient, cluster: Cluster
) -> None:
    view = client.get(f"{API}/namespaces", params={"days": 7}).json()
    assert (view["source"], view["openings"], view["opened_per_day"]) == ("none", [], None)
    cpu = next(item for item in view["rooms"] if item["resource"] == "cpu_request")
    # Per namespace: 1.4, 0.5 (from hour 72), 1.0 and 0.1 cores: 0.75; 80 / 0.75 = 106.
    assert cpu["per_namespace"] == pytest.approx(0.75)
    assert cpu["fits"] == 106
    assert cpu["planning"]["status"] == "no_data"
    # No memory per namespace and no pod totals: the answer is conditional.
    assert view["fit"]["namespaces"] == 106
    assert view["fit"]["conditional"] is True
