"""Recommendations from imported files to the API, checked against values calculated by hand."""

import csv
import io
from datetime import timedelta
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.analytics.rightsizing.engine import analyse
from app.core.config import Settings
from app.ingestion.importer import import_folder
from app.models import Cluster
from app.workers.handlers import DATA_CHANGED
from app.workers.main import Worker
from tests.factories import record, write_batch
from tests.integration.conftest import GIB, at

pytestmark = pytest.mark.integration

API = "/api/v1/optimization"
MIB = 1024**2
DAYS = 14
# Name, namespace, CPU request, CPU in use, replicas, memory request and memory in use in MiB.
WORKLOADS = {
    "big": ("shop-prod", 2.0, 0.5, 3, 4096, 1000),
    "small": ("shop-prod", 0.5, 0.8, 2, 512, 600),
    "fits": ("shop-test", 1.0, 0.8, 1, 1024, 800),
    '=evil: "x"': ("shop-test", 1.0, 0.2, 1, 1024, 100),
}


def workload_records() -> list[dict[str, Any]]:
    records = []
    for name, (namespace, cpu_request, cpu, replicas, memory_request, memory) in WORKLOADS.items():
        labels = {"namespace": namespace, "workload_kind": "Deployment", "workload_name": name}
        container = labels | {"container": "main"}
        for hour in range(DAYS * 24):
            daily = 1 + 0.1 * np.sin(hour * 2 * np.pi / 24)
            values = {
                "container_cpu_request": (cpu_request, "cores"),
                "container_cpu_limit": (cpu_request * 2, "cores"),
                "container_cpu_usage": (cpu * daily * 0.9, "cores"),
                "container_cpu_usage_max": (cpu * daily, "cores"),
                "container_cpu_throttled": (0, "ratio"),
                "container_memory_request": (memory_request * MIB, "bytes"),
                "container_memory_limit": (memory_request * 1.5 * MIB, "bytes"),
                "container_memory_working_set": (memory * daily * 0.9 * MIB, "bytes"),
                "container_memory_working_set_max": (memory * daily * MIB, "bytes"),
                "container_restarts": (0, "count"),
                "container_oom_kills": (0, "count"),
            }
            records += [
                record(hour, metric_name=metric, value=value, unit=unit, labels=container)
                for metric, (value, unit) in values.items()
            ]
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
def stored(engine: Engine, settings: Settings, session: Session) -> None:
    folder = settings.import_dir / "real-01"
    cluster = Cluster(
        cluster_id="real-01",
        display_name="Real",
        environment="TEST",
        source_type="local_folder",
        folder_path=str(folder),
    )
    session.add(cluster)
    session.commit()
    period = {"period_end": at(DAYS).isoformat()}
    write_batch(folder, "workloads", workload_records(), level="workload", file=period)
    totals = [record(hour, value=100) for hour in range(DAYS * 24)]
    write_batch(folder, "totals", totals, file=period)
    summary = import_folder(
        engine,
        settings,
        cluster_pk=cluster.id,
        folder=folder,
        job_id=None,
        progress=lambda *_: None,
    )
    assert (summary.batches_imported, summary.records_invalid) == (2, 0)


def run(client: TestClient, worker: Worker, **options: Any) -> None:
    job = client.post(f"{API}/runs", json={"cluster_id": "real-01", **options})
    assert job.status_code == 202, job.text
    assert worker.run_next()
    finished = client.get(f"/api/v1/jobs/{job.json()['id']}").json()
    assert finished["status"] == "completed", finished["error"]


def rows(client: TestClient, **filters: Any) -> list[dict[str, Any]]:
    response = client.get(f"{API}/recommendations", params={"cluster_id": "real-01", **filters})
    assert response.status_code == 200, response.text
    result: list[dict[str, Any]] = response.json()["items"]
    return result


def names(client: TestClient, **filters: Any) -> list[str]:
    return [item["workload_name"][:5] for item in rows(client, **filters)]


@pytest.mark.usefixtures("stored")
def test_recommendations_equal_numpy_on_the_stored_measurements(
    client: TestClient, worker: Worker
) -> None:
    run(client, worker)
    big = rows(client)[0]
    assert (big["workload_name"], big["namespace"]) == ("big", "shop-prod")
    used = 0.5 * (1 + 0.1 * np.sin(np.arange(DAYS * 24) * 2 * np.pi / 24))
    for name, percent in (("p50", 50), ("p95", 95), ("p99", 99)):
        assert big["cpu"]["usage"][name] == pytest.approx(np.percentile(used, percent))
    assert big["cpu"]["usage"]["mean"] == pytest.approx(0.45)
    assert (big["cpu"]["decision"], big["cpu"]["recommended"]) == ("reduce", 0.66)
    # Per replica on the left, all three replicas in the gain.
    assert big["cpu"]["gain"] == pytest.approx((2 - 0.66) * 3)
    assert big["memory"]["recommended"] == 1328 * MIB  # 1100 · 1.2, up to 16 MiB
    assert (big["replicas"], big["days"], big["coverage_pct"]) == (3, 14, 100)

    small = next(item for item in rows(client) if item["workload_name"] == "small")
    assert (small["cpu"]["decision"], small["memory"]["decision"]) == ("increase", "increase")
    assert small["cpu"]["gain"] == pytest.approx((0.5 - small["cpu"]["recommended"]) * 2)


@pytest.mark.usefixtures("stored")
def test_totals_equal_the_sum_of_containers(client: TestClient, worker: Worker) -> None:
    run(client, worker)
    for filters in ({}, {"namespace": "shop-prod"}, {"resource": "cpu", "decision": "reduce"}):
        items = rows(client, **filters)
        totals = client.get(f"{API}/summary", params={"cluster_id": "real-01", **filters}).json()
        assert totals["containers"] == len(items) > 0
        for resource in ("cpu", "memory"):
            found = totals[resource]
            current = sum((item[resource]["request"] or 0) * item["replicas"] for item in items)
            recommended = sum(
                (item[resource]["recommended"] or item[resource]["request"]) * item["replicas"]
                for item in items
            )
            gains = [item[resource]["gain"] for item in items]
            assert found["request"] == pytest.approx(current)
            assert found["recommended"] == pytest.approx(recommended)
            assert found["freed"] == pytest.approx(sum(gain for gain in gains if gain > 0))
            assert found["added"] == pytest.approx(-sum(gain for gain in gains if gain < 0))
            assert sum(found["freed_by_risk"].values()) == pytest.approx(found["freed"])
            assert sum(found["by_decision"].values()) == len(items)
        by_namespace = sum(item["cpu_gain"] for item in totals["namespaces"])
        assert by_namespace == pytest.approx(sum(item["cpu"]["gain"] for item in items))

    everything = client.get(f"{API}/summary", params={"kind": "real"}).json()
    assert (everything["kind"], everything["containers"], everything["workloads"]) == ("real", 4, 4)
    assert (everything["cluster_cpu_request"], everything["cluster_memory_request"]) == (100, None)
    assert everything["oom_risk"] == 1
    assert client.get(f"{API}/summary", params={"kind": "synthetic"}).json()["containers"] == 0


@pytest.mark.usefixtures("stored")
def test_filters_and_order(client: TestClient, worker: Worker) -> None:
    run(client, worker)
    assert names(client) == ["big", "=evil", "fits", "small"]
    assert names(client, sort="cpu_shortage")[0] == "small"
    assert names(client, search="SMA") == ["small"]
    assert names(client, search="%") == []
    assert names(client, resource="cpu", decision="keep") == ["fits"]
    assert names(client, resource="cpu", min_gain=1) == ["big"]
    assert names(client, resource="memory", min_gain=GIB) == ["big"]
    assert names(client, issue="oom") == ["small"]
    assert names(client, issue="throttled") == []
    assert names(client, min_coverage_pct=99, environment="TEST", limit=1, offset=1) == ["=evil"]
    assert names(client, environment="PROD") == []

    refused: list[dict[str, Any]] = [
        {"cluster_id": "real-01", "min_gain": 1},  # of which resource?
        {"environment": "TEST"},  # real or synthetic?
    ]
    for params in refused:
        assert client.get(f"{API}/recommendations", params=params).status_code == 422
    assert client.get(f"{API}/summary", params={"cluster_id": "none"}).status_code == 404


@pytest.mark.usefixtures("stored")
def test_a_new_analysis_replaces_the_old_one(
    client: TestClient, worker: Worker, engine: Engine
) -> None:
    run(client, worker)
    first = rows(client, search="big")[0]
    run(client, worker, cpu_margin_pct=100, days=7, critical_namespaces=["*-prod"])
    second = rows(client, search="big")[0]
    assert client.get(f"{API}/recommendations/{first['id']}").status_code == 404
    assert (second["critical"], second["days"]) == (True, 7)
    assert second["cpu"]["recommended"] > 1.6 * first["cpu"]["recommended"]
    assert second["cpu"]["risk"] == "medium"
    run_id = client.get(f"{API}/summary", params={"cluster_id": "real-01"}).json()["runs"][0]["id"]
    assert client.delete(f"{API}/runs/{run_id}").status_code == 204
    assert client.delete(f"{API}/runs/{run_id}").status_code == 404
    with engine.connect() as connection:
        left = connection.scalar(text("SELECT count(*) FROM resource_recommendations"))
    assert left == 0


@pytest.mark.usefixtures("stored")
def test_detail_has_a_patch_and_the_usage(client: TestClient, worker: Worker) -> None:
    run(client, worker)
    big = rows(client, search="big")[0]
    detail = client.get(f"{API}/recommendations/{big['id']}").json()
    assert detail["run"]["dataset"]["kind"] == "real"
    assert 'name: "big"' in detail["yaml"]
    assert "cpu: 660m" in detail["yaml"]
    assert "memory: 1328Mi" in detail["yaml"]
    fits = rows(client, search="fits")[0]
    assert client.get(f"{API}/recommendations/{fits['id']}").json()["yaml"] is None

    usage = client.get(f"{API}/recommendations/{big['id']}/usage", params={"max_points": 400})
    body = usage.json()
    assert body["bucket_seconds"] == 3600
    assert len(body["timestamps"]) == DAYS * 24
    assert body["cpu_busiest"][6] == pytest.approx(0.55)
    assert body["cpu_average"][6] == pytest.approx(0.495)
    assert body["memory_busiest"][6] == pytest.approx(1100 * MIB)


@pytest.mark.usefixtures("stored")
def test_exports(client: TestClient, worker: Worker) -> None:
    missing = client.get(f"{API}/export.yaml", params={"cluster_id": "real-01"})
    assert missing.status_code == 404
    run(client, worker)
    response = client.get(f"{API}/export.csv", params={"cluster_id": "real-01", "sort": "name"})
    assert "attachment" in response.headers["content-disposition"]
    lines = list(csv.DictReader(io.StringIO(response.text)))
    assert len(lines) == 4
    big = next(line for line in lines if line["workload_name"] == "big")
    assert float(big["cpu_gain_all_replicas_cores"]) == pytest.approx(4.02)
    assert (big["source"], big["cpu_recommended_cores"]) == ("real", "0.66")
    # A spreadsheet must not run a name as a formula.
    assert any(line["workload_name"].startswith("'=evil") for line in lines)

    patch = client.get(f"{API}/export.yaml", params={"cluster_id": "real-01"}).text
    assert patch.count("\n---\n") == 3  # nothing to change for one of four
    # A name from a file cannot add lines of its own.
    assert r'name: "=evil: \"x\""' in patch
    assert client.get(f"{API}/export.yaml", params={"kind": "real"}).status_code == 422


def test_analysis_needs_workload_measurements(client: TestClient, store: Any) -> None:
    store(days=2)
    response = client.post(f"{API}/runs", json={"cluster_id": "real-01"})
    assert response.status_code == 422
    assert "no workload measurements" in response.json()["detail"]
    for invalid in ({"days": 6}, {"cpu_margin_pct": -1}, {"critical_namespaces": ["a b"]}):
        body = {"cluster_id": "real-01", **invalid}
        assert client.post(f"{API}/runs", json=body).status_code == 422


@pytest.mark.usefixtures("stored")
def test_only_one_analysis_at_a_time(client: TestClient) -> None:
    assert client.post(f"{API}/runs", json={"cluster_id": "real-01"}).status_code == 202
    assert client.post(f"{API}/runs", json={"cluster_id": "real-01"}).status_code == 409


def test_generated_autoscaled_workloads_are_not_exported_as_safe(
    client: TestClient, worker: Worker
) -> None:
    body = {
        "name": "Generated",
        "scenario": "over_provisioned",
        "days": 14,
        "resolution_minutes": 60,
        "over_allocation_pct": 300,
        "deployments": 30,
        "clusters": [{"cluster_id": "made-01"}],
    }
    assert client.post("/api/v1/synthetic/generate", json=body).status_code == 202
    assert worker.run_next()
    job = client.post(f"{API}/runs", json={"cluster_id": "made-01"})
    assert job.status_code == 202
    assert worker.run_next()
    params = {"cluster_id": "made-01"}
    risky = client.get(
        f"{API}/recommendations", params={**params, "resource": "cpu", "risk": "high"}
    ).json()["items"]
    assert risky
    assert all(item["autoscaled"] for item in risky)
    safe = client.get(f"{API}/export.yaml", params=params).text
    everything = client.get(f"{API}/export.yaml", params={**params, "include_high_risk": True}).text
    assert everything.count("cpu:") >= safe.count("cpu:") + len(risky)
    summary = client.get(f"{API}/summary", params=params).json()
    assert summary["kind"] == "synthetic"
    assert summary["cpu"]["request"] < summary["cluster_cpu_request"]
    assert timedelta(days=13) < timedelta(days=risky[0]["days"])


@pytest.mark.usefixtures("stored")
def test_data_deleted_during_the_analysis_gives_a_reason(
    client: TestClient, worker: Worker, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other worker can delete a dataset while this one calculates."""

    def delete_first(*arguments: Any) -> Any:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM datasets"))
        return analyse(*arguments)

    monkeypatch.setattr("app.services.optimization.analyse", delete_first)
    job = client.post(f"{API}/runs", json={"cluster_id": "real-01"}).json()
    assert worker.run_next()
    finished = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert (finished["status"], finished["error"]) == ("failed", DATA_CHANGED)
