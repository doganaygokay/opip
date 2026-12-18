import gzip
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.workers.main import Worker
from tests.factories import record, write_batch

pytestmark = pytest.mark.integration

CLUSTER: dict[str, Any] = {"cluster_id": "c-1", "display_name": "One", "environment": "NONPROD"}


def small(**overrides: Any) -> dict[str, Any]:
    return {
        "name": "small",
        "days": 14,
        "resolution_minutes": 60,
        "deployments": 3,
        "clusters": [{"cluster_id": "syn-01"}, {"cluster_id": "syn-02", "worker_nodes": 6}],
        "end_at": "2026-06-01T00:00:00Z",
    } | overrides


def generate(client: TestClient, worker: Worker, **overrides: Any) -> dict[str, Any]:
    response = client.post("/api/v1/synthetic/generate", json=small(**overrides))
    assert response.status_code == 202, response.text
    assert worker.run_next()
    job: dict[str, Any] = client.get(f"/api/v1/jobs/{response.json()['job']['id']}").json()
    assert job["status"] == "completed", job
    return {"uid": response.json()["dataset_uid"], **job["result"]}


def test_cluster_is_created_changed_and_disabled(client: TestClient) -> None:
    created = client.post(
        "/api/v1/clusters", json=CLUSTER | {"group_name": "pair", "cpu_warning_pct": 70}
    )
    assert created.status_code == 201
    assert created.json()["group"]["name"] == "pair"
    assert client.post("/api/v1/clusters", json=CLUSTER).status_code == 409

    changed = client.patch("/api/v1/clusters/c-1", json={"enabled": False})
    assert changed.status_code == 200
    body = changed.json()
    assert (body["enabled"], body["display_name"], body["cpu_warning_pct"]) == (False, "One", 70)
    assert body["group"]["name"] == "pair"
    assert client.patch("/api/v1/clusters/c-1", json={"group_name": ""}).json()["group"] is None
    assert client.get("/api/v1/clusters/absent").status_code == 404


@pytest.mark.parametrize(
    "invalid",
    [
        {"cluster_id": "Bad Name"},
        {"cluster_id": "../x"},
        {"display_name": " "},
        {"environment": "STAGING"},
        {"timezone": "Mars/Base"},
        {"cpu_warning_pct": 0},
        {"openshift_version": "latest"},
        {"source_type": "local_folder"},
        {"source_type": "local_folder", "folder_path": "/etc"},
        {"source_type": "local_folder", "folder_path": "C:\\data"},
        {"unknown": 1},
    ],
    ids=str,
)
def test_invalid_cluster_is_refused(client: TestClient, invalid: dict[str, Any]) -> None:
    assert client.post("/api/v1/clusters", json=CLUSTER | invalid).status_code == 422


def test_update_cannot_clear_required_fields(client: TestClient) -> None:
    client.post("/api/v1/clusters", json=CLUSTER)
    for body in ({"display_name": ""}, {"display_name": None}, {"enabled": None}):
        assert client.patch("/api/v1/clusters/c-1", json=body).status_code == 422


def test_requests_from_other_sites_are_refused(client: TestClient) -> None:
    headers = {"Sec-Fetch-Site": "cross-site"}
    assert client.post("/api/v1/clusters", json=CLUSTER, headers=headers).status_code == 403
    assert client.get("/api/v1/clusters", headers=headers).status_code == 200
    assert client.get("/api/v1/clusters", headers={"Host": "evil.example"}).status_code == 400


def test_folder_source_from_check_to_summary(
    client: TestClient, worker: Worker, settings: Settings
) -> None:
    folder = settings.import_dir / "real-01"
    body = CLUSTER | {
        "cluster_id": "real-01",
        "source_type": "shared_folder",
        "folder_path": str(folder),
    }
    assert client.post("/api/v1/clusters", json=body).status_code == 201
    missing = client.post("/api/v1/clusters/real-01/test-source").json()
    assert not missing["ok"] and "does not exist" in missing["message"]

    stopped = record(0, metric_name="cluster_cpu_usage")
    write_batch(folder, "b1", [stopped, record(4), record(5)])
    listing = client.get("/api/v1/folders").json()
    assert [(f["name"], f["has_batches"]) for f in listing["folders"]] == [("real-01", True)]
    check = client.post("/api/v1/clusters/real-01/test-source").json()
    assert (check["ok"], check["batches_new"], check["files_found"]) == (True, 1, 1)
    assert check["first_timestamp"].startswith("2026-06-01T00")

    request = {"cluster_id": "real-01"}
    assert client.post("/api/v1/imports", json=request).status_code == 202
    assert client.post("/api/v1/imports", json=request).status_code == 409
    worker.run_next()
    assert client.get("/api/v1/jobs").json()[0]["subject"] == "real-01"

    history = client.get("/api/v1/imports", params={"cluster_id": "real-01"}).json()
    assert (history["total"], history["items"][0]["source"]) == (1, "real")
    detail = client.get(f"/api/v1/imports/{history['items'][0]['id']}").json()
    assert detail["files"][0]["level"] == "cluster"
    summary = client.get("/api/v1/metrics/summary").json()[0]
    assert summary["values"] == {"cluster_cpu_request": 105}  # usage stopped earlier
    assert summary["dataset"]["kind"] == "real"
    quality = client.get("/api/v1/data-quality").json()[0]
    assert quality["stale"] is True
    assert quality["levels"][0]["actual_records"] == 3
    assert client.post("/api/v1/clusters/real-01/test-source").json()["batches_new"] == 0

    # A cluster with real data can never become a synthetic one.
    change = client.patch("/api/v1/clusters/real-01", json={"source_type": "synthetic"})
    assert change.status_code == 409
    generated = client.post(
        "/api/v1/synthetic/generate", json=small(clusters=[{"cluster_id": "real-01"}])
    )
    assert generated.status_code == 409


def test_folder_listing_stays_inside_the_root(client: TestClient, settings: Settings) -> None:
    (settings.import_dir / "link").symlink_to("/etc")
    (settings.import_dir / "plain").mkdir()
    assert [f["name"] for f in client.get("/api/v1/folders").json()["folders"]] == ["plain"]
    for path in ("/etc", "..", str(settings.import_dir / "link"), "absent"):
        assert client.get("/api/v1/folders", params={"path": path}).status_code == 422


def file_totals(root: Path) -> tuple[int, dict[str, float]]:
    """Number of records, and the latest value of each cluster metric, straight from the files."""
    latest: dict[str, tuple[str, float]] = {}
    count = 0
    for path in root.rglob("*.jsonl.gz"):
        for line in gzip.decompress(path.read_bytes()).splitlines():
            count += 1
            item = json.loads(line)
            name = item["metric_name"]
            if name.startswith("cluster_"):
                latest[name] = max(latest.get(name, ("", 0)), (item["timestamp"], item["value"]))
    return count, {name: value for name, (_, value) in latest.items()}


def test_generated_data_reaches_the_summary_unchanged(
    client: TestClient, worker: Worker, settings: Settings
) -> None:
    result = generate(client, worker)
    assert result["batches_imported"] == 4  # two clusters, two weeks
    assert result["batches_rejected"] == result["records_invalid"] == 0

    count, latest = file_totals(settings.synthetic_dir / result["uid"] / "syn-01")
    other, _ = file_totals(settings.synthetic_dir / result["uid"] / "syn-02")
    assert result["records_written"] == result["records_imported"] == count + other
    summaries = client.get("/api/v1/metrics/summary").json()
    assert [s["cluster_id"] for s in summaries] == ["syn-01", "syn-02"]
    assert summaries[0]["values"] == latest
    assert summaries[0]["dataset"]["kind"] == "synthetic"

    quality = client.get("/api/v1/data-quality", params={"cluster_id": "syn-01"}).json()[0]
    assert [level["level"] for level in quality["levels"]] == ["cluster", "node", "workload"]
    assert all(95 < level["coverage_pct"] < 100 for level in quality["levels"])
    assert all(level["missing_metrics"] == [] for level in quality["levels"])
    assert quality["stale"] is None

    truth = settings.ground_truth_dir / result["uid"] / "syn-01.json"
    assert json.loads(truth.read_text())["resources"]["cpu"]["growth_per_day_configured"] == 1.2
    assert not list(settings.synthetic_dir.rglob("syn-01.json"))


def test_repeating_a_generator_job_adds_nothing(
    client: TestClient, worker: Worker, session: Session
) -> None:
    """A job can run twice when its worker dies after finishing the work."""
    count = text(
        "SELECT (SELECT count(*) FROM cluster_metrics) + (SELECT count(*) FROM node_metrics)"
        " + (SELECT count(*) FROM workload_metrics)"
    )
    generate(client, worker)
    before = session.execute(count).scalar_one()
    session.execute(text("UPDATE jobs SET status = 'queued'"))
    session.commit()
    assert worker.run_next()
    job = client.get("/api/v1/jobs").json()[0]
    assert job["status"] == "completed"
    assert (job["result"]["batches_imported"], job["result"]["batches_skipped"]) == (0, 4)
    assert session.execute(count).scalar_one() == before > 0
    assert client.get("/api/v1/synthetic/datasets").json()[0]["records"] == before


def test_same_seed_gives_identical_files(
    client: TestClient, worker: Worker, settings: Settings
) -> None:
    contents = []
    for _ in range(2):
        root = settings.synthetic_dir / generate(client, worker)["uid"]
        contents.append([path.read_bytes() for path in sorted(root.rglob("*.jsonl.gz"))])
    assert contents[0] == contents[1] != []


def test_damaged_data_scenario_is_reported(client: TestClient, worker: Worker) -> None:
    result = generate(
        client, worker, scenario="data_quality_problems", invalid_pct=2, duplicate_pct=3
    )
    assert result["batches_rejected"] == 2
    assert result["records_invalid"] > 0 and result["records_duplicate"] > 0
    rejected = client.get("/api/v1/imports", params={"status": "rejected"}).json()
    assert rejected["total"] == 2 and "missing" in rejected["items"][0]["reason"]
    cluster = client.get("/api/v1/clusters/syn-01").json()  # one batch was good, one was not
    assert cluster["last_import_success_at"] and cluster["last_import_failure_at"]


def test_deleting_a_dataset_returns_to_the_previous_one(
    client: TestClient, worker: Worker, settings: Settings
) -> None:
    first, second = generate(client, worker)["uid"], generate(client, worker)["uid"]

    def active() -> set[str]:
        return {s["dataset"]["uid"] for s in client.get("/api/v1/metrics/summary").json()}

    assert active() == {second}
    assert client.delete(f"/api/v1/synthetic/datasets/{second}").status_code == 202
    assert client.delete(f"/api/v1/synthetic/datasets/{second}").status_code == 409
    worker.run_next()
    assert active() == {first}
    assert not (settings.synthetic_dir / second).exists()
    datasets = client.get("/api/v1/synthetic/datasets").json()
    assert [(d["uid"], d["active_for"]) for d in datasets] == [(first, ["syn-01", "syn-02"])]


def test_generator_limits(client: TestClient) -> None:
    def post(**overrides: Any) -> Any:
        return client.post("/api/v1/synthetic/generate", json=small(**overrides))

    cases: tuple[dict[str, Any], ...] = (
        {"days": 13},
        {"days": 366},
        {"clusters": []},
        {"clusters": [{"cluster_id": "a"}, {"cluster_id": "a"}]},
        {"end_at": "2999-01-01T00:00:00Z"},
        {"resolution_minutes": 60, "workload_resolution_minutes": 15},
        {"clusters": [{"cluster_id": "a", "cpu_growth_per_day": -50}]},
    )
    for invalid in cases:
        assert post(**invalid).status_code == 422, invalid
    huge = post(days=365, resolution_minutes=5, workload_resolution_minutes=5, deployments=400)
    assert huge.status_code == 422 and "limit" in huge.json()["detail"]
    for preset in client.get("/api/v1/synthetic/presets").json():
        estimate = client.post("/api/v1/synthetic/estimate", json=preset["params"])
        assert 0 < estimate.json()["records"] < estimate.json()["max_records"]
