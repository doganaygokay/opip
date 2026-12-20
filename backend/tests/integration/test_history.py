"""History results are compared with direct SQL, and with values worked out by hand."""

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.importer import import_folder
from app.models import Cluster
from app.workers.main import Worker
from tests.factories import START, record, write_batch

pytestmark = pytest.mark.integration

HISTORY = "/api/v1/metrics/history"
REQUEST, ALLOCATABLE = "cluster_cpu_request", "cluster_cpu_allocatable"


def at(hour: float) -> str:
    return (START + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def load(engine: Engine, settings: Settings, session: Session) -> Any:
    """Store records of a real cluster through the importer."""

    def run(slug: str, records: list[dict[str, Any]], level: str = "cluster") -> None:
        folder = settings.import_dir / slug
        cluster = session.query(Cluster).filter_by(cluster_id=slug).one_or_none()
        if cluster is None:
            cluster = Cluster(
                cluster_id=slug,
                display_name=slug.upper(),
                environment="TEST",
                source_type="local_folder",
                folder_path=str(folder),
            )
            session.add(cluster)
            session.commit()
        period = {"period_end": (START + timedelta(days=3)).isoformat(), "interval_seconds": 3600}
        write_batch(
            folder,
            f"{level}-batch",
            [item | {"cluster_id": slug} for item in records],
            level=level,
            manifest={"cluster_id": slug},
            file=period,
        )
        summary = import_folder(
            engine,
            settings,
            cluster_pk=cluster.id,
            folder=folder,
            job_id=None,
            progress=lambda *_: None,
        )
        assert summary.records_imported == len(records)

    return run


def get(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get(HISTORY, params=params)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def test_every_measurement_is_returned_and_gaps_stay_empty(client: TestClient, load: Any) -> None:
    load("real-01", [record(hour) for hour in (0, 1, 4)])
    body = get(client, cluster_id="real-01", metric=REQUEST)
    assert (body["interval_seconds"], body["bucket_seconds"]) == (3600, 3600)
    assert body["timestamps"] == [at(hour) for hour in range(5)]
    [series] = body["series"]
    assert series["average"] == series["maximum"] == [100, 101, None, None, 104]
    assert (series["kind"], series["unit"], series["node"]) == ("real", "cores", None)
    assert series["statistics"]["latest"] == 104
    assert series["statistics"]["average"] == pytest.approx(305 / 3)


def test_buckets_keep_average_and_peaks(client: TestClient, load: Any) -> None:
    load("real-01", [record(hour) for hour in range(40) if hour not in (3, 4, 5)])
    body = get(client, cluster_id="real-01", metric=REQUEST, max_points=20)
    assert body["bucket_seconds"] == 3 * 3600
    [series] = body["series"]
    assert series["average"][:3] == [101, None, 107]
    assert (series["minimum"][0], series["maximum"][0]) == (100, 102)
    assert (series["average"][-1], series["maximum"][-1]) == (139, 139)  # one hour only
    # The statistics use every measurement once, not the average of unequal buckets.
    values = [100 + hour for hour in range(40) if hour not in (3, 4, 5)]
    assert series["statistics"]["average"] == pytest.approx(sum(values) / len(values))


def test_ratio_uses_measurements_of_the_same_moment(client: TestClient, load: Any) -> None:
    capacity = [(0, 200.0), (1, 400.0), (2, 0.0)]  # hour 3 has no capacity
    load(
        "real-01",
        [record(hour, value=100) for hour in range(4)]
        + [record(hour, metric_name=ALLOCATABLE, value=value) for hour, value in capacity],
    )
    body = get(client, cluster_id="real-01", metric=f"{REQUEST}/{ALLOCATABLE}")
    [series] = body["series"]
    assert series["unit"] == "ratio"
    assert series["average"] == [0.5, 0.25, None, None]
    assert series["statistics"]["average"] == 0.375


def test_period_filters(client: TestClient, load: Any) -> None:
    load("real-01", [record(hour) for hour in range(60)])

    def period(**params: Any) -> tuple[str, str, int]:
        body = get(client, cluster_id="real-01", metric=REQUEST, **params)
        return body["start"], body["end"], len(body["timestamps"])

    assert period() == (at(0), at(60), 60)
    assert period(days=1) == (at(36), at(60), 24)  # counted from the newest data
    assert period(start=at(10), end=at(20)) == (at(10), at(20), 10)
    assert period(end=at(30), days=1) == (at(6), at(30), 24)
    assert period(start="1970-01-01T00:00:00Z", end="2999-01-01T00:00:00Z")[2] == 60

    outside = get(client, cluster_id="real-01", metric=REQUEST, start="2999-01-01T00:00:00Z")
    assert (outside["start"], outside["timestamps"], outside["series"]) == (None, [], [])


def test_clusters_are_compared_on_one_axis(client: TestClient, load: Any) -> None:
    load("real-01", [record(hour) for hour in (0, 1)])
    load("real-02", [record(hour, value=7) for hour in (1, 2)])
    body = get(client, cluster_id=["real-02", "real-01"], metric=REQUEST)
    assert [(s["cluster_id"], s["average"]) for s in body["series"]] == [
        ("real-01", [100, 101, None]),
        ("real-02", [None, 7, 7]),
    ]
    assert [s["statistics"]["latest"] for s in body["series"]] == [101, 7]


def node_records(
    node: str, hours: Any, role: str | None = None, **metrics: float
) -> list[dict[str, Any]]:
    labels = {"node": node} if role is None else {"node": node, "node_role": role}
    return [
        record(
            hour,
            metric_name=f"node_{name}",
            value=value,
            unit="cores" if name.startswith("cpu") else "count",
            labels=labels,
        )
        for hour in hours
        for name, value in metrics.items()
    ]


def test_nodes_and_their_history(client: TestClient, load: Any) -> None:
    load(
        "real-01",
        [
            *node_records("n1", range(40), ready=1, cpu_usage=2),
            *node_records("n2", range(30), ready=1, cpu_usage=3),
            *node_records("n2", range(30, 40), ready=0),
            *node_records("n3", range(10), ready=1, cpu_usage=4),
        ],
        level="node",
    )
    nodes = client.get("/api/v1/clusters/real-01/nodes").json()
    assert [(n["node"], n["status"], n["last_seen"]) for n in nodes] == [
        ("n1", "ready", at(39)),
        ("n2", "not_ready", at(39)),
        ("n3", "removed", at(9)),
    ]
    assert nodes[0]["values"] == {"node_ready": 1, "node_cpu_usage": 2}
    assert nodes[1]["values"] == {"node_ready": 0}  # its last usage is not current

    body = get(client, cluster_id="real-01", metric="node_cpu_usage", node="n2")
    [series] = body["series"]
    assert series["node"] == "n2"
    assert series["average"] == [3] * 30 + [None] * 10
    assert client.get("/api/v1/clusters/absent/nodes").status_code == 404


def test_nodes_of_every_role_with_the_newest_role(client: TestClient, load: Any) -> None:
    load(
        "real-01",
        [
            *node_records("a-worker", range(10), ready=1),
            *node_records("m-0", range(10), role="control-plane", ready=1),
            *node_records("i-0", range(10), role="infra", ready=0),
            *node_records("x-0", range(10), role="other", ready=1),
            # Became an infra node: its newest values and role count, the history stays whole.
            *node_records("moved", range(5), role="worker", ready=1, cpu_usage=2),
            *node_records("moved", range(5, 10), role="infra", ready=1, cpu_usage=3),
        ],
        level="node",
    )
    nodes = client.get("/api/v1/clusters/real-01/nodes").json()
    assert [(n["node"], n["role"], n["status"]) for n in nodes] == [
        ("m-0", "control-plane", "ready"),
        ("i-0", "infra", "not_ready"),
        ("moved", "infra", "ready"),
        ("a-worker", "worker", "ready"),
        ("x-0", "other", "ready"),
    ]
    assert nodes[2]["values"] == {"node_ready": 1, "node_cpu_usage": 3}
    body = get(client, cluster_id="real-01", metric="node_cpu_usage", node="moved")
    [series] = body["series"]
    assert series["average"][:10] == [2] * 5 + [3] * 5


def test_export_contains_every_measurement(client: TestClient, load: Any) -> None:
    load("real-01", [record(0), record(1, quality="suspect"), record(2)])
    params = {"cluster_id": "real-01", "metric": REQUEST, "end": at(2)}
    response = client.get("/api/v1/metrics/export", params=params)
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="opip-real-01-' in response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows == [
        ["timestamp", "cluster_id", "source", "metric_name", "node", "value", "unit", "quality"],
        [at(0), "real-01", "real", REQUEST, "", "100.0", "cores", "valid"],
        [at(1), "real-01", "real", REQUEST, "", "101.0", "cores", "suspect"],
    ]


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"metric": "nonsense"}, 422),
        ({"metric": f"{REQUEST}/cluster_memory_allocatable"}, 422),
        ({"metric": [REQUEST, "node_cpu_usage"]}, 422),
        ({"metric": "container_cpu_usage"}, 422),
        ({"metric": "node_cpu_usage"}, 422),
        ({"metric": REQUEST, "node": "n1"}, 422),
        ({"metric": REQUEST, "start": at(2), "end": at(1)}, 422),
        ({"metric": REQUEST, "start": at(2), "days": 1}, 422),
        ({"metric": REQUEST, "start": "2026-06-01T00:00:00"}, 422),
        ({"metric": REQUEST, "max_points": 1}, 422),
        ({"metric": REQUEST, "cluster_id": "absent"}, 404),
        ({"metric": REQUEST, "cluster_id": [f"c{n}" for n in range(7)]}, 422),
    ],
    ids=str,
)
def test_invalid_selection(
    client: TestClient, load: Any, params: dict[str, Any], status: int
) -> None:
    load("real-01", [record(0)])
    query = {"cluster_id": "real-01"} | params
    assert client.get(HISTORY, params=query).status_code == status
    if "max_points" not in params:
        assert client.get("/api/v1/metrics/export", params=query).status_code == status


def test_cluster_without_data_has_an_empty_history(client: TestClient) -> None:
    body = {"cluster_id": "c-1", "display_name": "One", "environment": "TEST"}
    client.post("/api/v1/clusters", json=body)
    assert get(client, cluster_id="c-1", metric=REQUEST)["series"] == []
    assert client.get("/api/v1/clusters/c-1/nodes").json() == []


def test_generated_history_equals_direct_sql(
    client: TestClient, worker: Worker, session: Session, load: Any
) -> None:
    generate = {
        "name": "small",
        "days": 14,
        "deployments": 2,
        "clusters": [{"cluster_id": "syn-01"}, {"cluster_id": "syn-02", "worker_nodes": 6}],
    }
    for seed in (1, 2):  # the older dataset must not leak into the result
        assert (
            client.post("/api/v1/synthetic/generate", json=generate | {"seed": seed}).status_code
            == 202
        )
        assert worker.run_next()

    metrics = [REQUEST, "cluster_memory_working_set", "cluster_pods_running"]
    body = get(client, cluster_id=["syn-01", "syn-02"], metric=metrics, max_points=50)
    assert len(body["series"]) == 6
    rows = session.execute(
        text(
            """
            SELECT c.cluster_id, s.metric_name,
                   to_timestamp(floor(extract(epoch FROM m.timestamp) / :width) * :width) AS at,
                   avg(m.value), min(m.value), max(m.value)
            FROM cluster_metrics m
            JOIN metric_series s ON s.id = m.series_id
            JOIN clusters c ON c.id = s.cluster_id AND c.active_dataset_id = s.dataset_id
            WHERE s.metric_name = ANY(:metrics)
            GROUP BY 1, 2, 3
            """
        ),
        {"width": body["bucket_seconds"], "metrics": metrics},
    ).all()
    expected = {(row[0], row[1], row[2].astimezone(UTC)): row[3:] for row in rows}
    actual = {
        (series["cluster_id"], series["metric"], datetime.fromisoformat(stamp)): values
        for series in body["series"]
        for stamp, *values in zip(
            body["timestamps"],
            series["average"],
            series["minimum"],
            series["maximum"],
            strict=True,
        )
        if values[0] is not None
    }
    assert actual.keys() == expected.keys()
    for key, values in expected.items():
        assert actual[key] == pytest.approx(list(values))

    # Real and synthetic data are never combined.
    load("real-01", [record(0)])
    mixed = {"cluster_id": ["syn-01", "real-01"], "metric": REQUEST}
    assert client.get(HISTORY, params=mixed).status_code == 422
