"""Forecasts of a stored cluster whose growth, capacity and crossing dates are known."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.workers.main import Worker
from tests.integration.conftest import Store, at

pytestmark = pytest.mark.integration

FORECASTS = "/api/v1/forecasts"


def start(client: TestClient, **options: Any) -> dict[str, Any]:
    response = client.post(FORECASTS, json={"cluster_id": "real-01", **options})
    assert response.status_code == 202, response.text
    result: dict[str, Any] = response.json()
    return result


def calculate(client: TestClient, worker: Worker, **options: Any) -> dict[str, Any]:
    job = start(client, **options)
    assert worker.run_next()
    job = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert job["status"] == "completed", job["error"]
    result: dict[str, Any] = client.get(f"{FORECASTS}/{job['result']['forecast_id']}").json()
    return result


def series_of(body: dict[str, Any], metric: str) -> dict[str, Any]:
    result: dict[str, Any] = next(s for s in body["series"] if s["metric_name"] == metric)
    return result


@pytest.mark.parametrize("model", ["linear", "huber", "theil_sen"])
def test_growth_and_threshold_dates(
    client: TestClient, worker: Worker, store: Store, model: str
) -> None:
    store()
    body = calculate(client, worker, model=model, horizon_days=60)
    assert (body["origin"], body["dataset"]["kind"]) == ("2026-06-29T00:00:00Z", "real")
    cpu = series_of(body, "cluster_cpu_request")
    assert cpu["growth_per_day"] == pytest.approx(2, rel=0.001)
    assert cpu["capacity"] == 480
    assert cpu["level"] == pytest.approx(356, abs=0.1)
    assert cpu["level_at_end"] == pytest.approx(476, abs=0.2)

    found = {item["threshold_pct"]: item for item in cpu["crossings"]}
    assert list(found) == [70, 80, 85, 90, 100]  # 85 is the setting of the cluster
    assert found[70]["average"] == "exceeded"
    assert found[70]["average_at"] is None
    # 80% of 480 is 384, which 300 + 2 a day reaches on day 42.
    assert found[80]["average"] == "reached"
    reached = datetime.fromisoformat(found[80]["average_at"])
    assert abs(reached - at(42)) <= timedelta(hours=2)
    # 100% is reached on day 90, two days after the horizon.
    assert (found[100]["average"], found[100]["average_at"]) == ("beyond_horizon", None)

    memory = series_of(body, "cluster_memory_request")
    assert {item["average"] for item in memory["crossings"]} == {"not_growing"}
    assert all(item["peak_at"] is item["earliest_at"] is None for item in memory["crossings"])


def test_nodes_are_calculated_from_every_resource(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store()
    nodes = calculate(client, worker, horizon_days=60, headroom_pct=20)["nodes"]
    # CPU: 476 / (60 * 0.8) = 9.9; memory: 900 / (240 * 0.8) = 4.7; pods: 1000 / (250 * 0.8) = 5.
    assert [item["nodes"] for item in nodes["resources"]] == [10, 5, 5]
    assert (nodes["current"], nodes["required"], nodes["additional"]) == (8, 10, 2)
    cpu = nodes["resources"][0]
    assert cpu["additional_capacity"] == pytest.approx(476 / 0.8 - 480, abs=0.5)


def test_no_node_count_when_a_resource_is_unknown(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(without=("cluster_pods_max", "cluster_memory_request"))
    body = calculate(client, worker)
    assert body["nodes"] is None
    assert any("cluster_memory_request" in warning for warning in body["warnings"])
    pods = series_of(body, "cluster_pods_running")
    assert (pods["capacity"], pods["crossings"]) == (None, [])
    assert any("Capacity was not measured" in warning for warning in pods["warnings"])


def test_forecast_is_stored(
    client: TestClient, worker: Worker, store: Store, engine: Engine
) -> None:
    store()
    body = calculate(client, worker, model="linear", horizon_days=7)
    with engine.connect() as connection:
        count, first, last, value = connection.execute(
            text(
                "SELECT count(*), min(p.timestamp), max(p.timestamp), max(p.value)"
                " FROM forecast_points p JOIN forecast_series s ON s.id = p.series_id"
                " WHERE s.metric_name = 'cluster_cpu_request'"
            )
        ).one()
    assert (count, first, last) == (168, at(28), at(35) - timedelta(hours=1))
    assert value == pytest.approx(300 + 2 * 35, abs=0.1)

    listed = client.get(FORECASTS, params={"cluster_id": "real-01"}).json()
    assert [item["id"] for item in listed["items"]] == [body["id"]]
    assert client.get(FORECASTS, params={"cluster_id": "other"}).json()["total"] == 0

    assert client.delete(f"{FORECASTS}/{body['id']}").status_code == 204
    assert client.get(f"{FORECASTS}/{body['id']}").status_code == 404
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM forecast_points")).scalar() == 0


def test_chart_continues_the_history(client: TestClient, worker: Worker, store: Store) -> None:
    store()
    body = calculate(client, worker, model="linear", horizon_days=7)
    url = f"{FORECASTS}/{body['id']}/chart"
    chart = client.get(
        url, params={"metric": "cluster_cpu_request", "history_days": 2, "max_points": 500}
    ).json()
    assert chart["bucket_seconds"] == 3600
    assert len(chart["timestamps"]) == 9 * 24
    split = chart["timestamps"].index(chart["origin"])
    assert split == 48
    assert None not in chart["observed"][:split]
    assert set(chart["observed"][split:]) == {None}
    assert set(chart["forecast"][:split]) == {None}
    assert None not in chart["forecast"][split:] + chart["upper_95"][split:]
    assert chart["fitted"][:split] == pytest.approx(chart["observed"][:split], abs=0.01)
    assert set(chart["capacity"]) == {480}

    # Reduced for long periods; the first day of the forecast averages 300 + 2 * 28.5.
    daily = client.get(url, params={"metric": "cluster_cpu_request", "max_points": 35}).json()
    assert daily["bucket_seconds"] == 86_400
    assert daily["forecast"][28] == pytest.approx(357, abs=0.01)

    assert client.get(url, params={"metric": "cluster_namespaces"}).status_code == 404


def test_short_history_warns_and_shows_no_interval(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=15)
    body = calculate(client, worker, horizon_days=30)
    assert any("Only 15 days" in warning for warning in body["warnings"])
    assert any("unvalidated" in warning for warning in body["warnings"])
    assert any("days old" in warning for warning in body["warnings"]) == (
        datetime.now(UTC) - at(15) > timedelta(days=1)
    )
    cpu = series_of(body, "cluster_cpu_request")
    assert cpu["interval_days"] == 0
    assert any("No prediction interval" in warning for warning in cpu["warnings"])
    assert cpu["growth_low"] is None
    assert body["nodes"]["required_upper"] is None


def test_too_little_history_is_refused(client: TestClient, worker: Worker, store: Store) -> None:
    missing = client.post(FORECASTS, json={"cluster_id": "real-01"})
    assert missing.status_code == 404
    store(days=5)
    refused = client.post(FORECASTS, json={"cluster_id": "real-01", "model": "huber"})
    assert refused.status_code == 422
    assert "needs at least 14 days" in refused.json()["detail"]
    assert calculate(client, worker, model="naive", horizon_days=1)["series"]


def test_training_period_is_limited(client: TestClient, worker: Worker, store: Store) -> None:
    store()
    body = calculate(client, worker, training_days=14)
    assert body["training_start"] == "2026-06-15T00:00:00Z"


@pytest.mark.parametrize(
    "options", [{"horizon_days": 0}, {"horizon_days": 181}, {"model": "magic"}, {"other": 1}]
)
def test_invalid_options(client: TestClient, options: dict[str, Any]) -> None:
    response = client.post(FORECASTS, json={"cluster_id": "real-01", **options})
    assert response.status_code == 422


def test_equal_forecast_is_not_queued_twice(client: TestClient, store: Store) -> None:
    store()
    start(client)
    assert client.post(FORECASTS, json={"cluster_id": "real-01"}).status_code == 409
    start(client, horizon_days=7)


def test_repeating_a_job_replaces_its_forecast(
    client: TestClient, worker: Worker, store: Store, engine: Engine
) -> None:
    store()
    calculate(client, worker, model="naive", horizon_days=1)
    with engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET status = 'queued', finished_at = NULL"))
    assert worker.run_next()
    assert client.get(FORECASTS).json()["total"] == 1


def test_deleted_dataset_takes_its_forecasts_along(
    client: TestClient, worker: Worker, store: Store, engine: Engine
) -> None:
    store()
    calculate(client, worker, model="naive", horizon_days=1)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM datasets"))
    assert client.get(FORECASTS).json()["total"] == 0
    assert client.post(FORECASTS, json={"cluster_id": "real-01"}).status_code == 422
