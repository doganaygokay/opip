"""Events, automatic model choice and backtests of a stored cluster whose answer is known."""

from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.workers.main import Worker
from tests.integration.conftest import Store, at
from tests.integration.test_forecasts import calculate, series_of

pytestmark = pytest.mark.integration

EVENTS = "/api/v1/events"
TESTS = "/api/v1/models/performance"
CPU = "cluster_cpu_request"
WORKERS = "cluster_workers_total"


def event(**overrides: Any) -> dict[str, Any]:
    return {
        "cluster_id": "real-01",
        "name": "Migration",
        "kind": "step",
        "starts_at": at(20).isoformat(),
        "impacts": {},
    } | overrides


def register(client: TestClient, **overrides: Any) -> dict[str, Any]:
    response = client.post(EVENTS, json=event(**overrides))
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def run_test(client: TestClient, worker: Worker, **options: Any) -> dict[str, Any]:
    job = client.post(TESTS, json={"cluster_id": "real-01", **options})
    assert job.status_code == 202, job.text
    assert worker.run_next()
    finished = client.get(f"/api/v1/jobs/{job.json()['id']}").json()
    assert finished["status"] == "completed", finished["error"]
    result: dict[str, Any] = client.get(f"{TESTS}/{finished['result']['backtest_id']}").json()
    return result


# Events


def test_event_is_stored_changed_and_deleted(client: TestClient, store: Store) -> None:
    missing = client.post(EVENTS, json=event())
    assert missing.status_code == 404
    store(days=2)
    created = register(client, name="  Migration ", impacts={CPU: 50, "cluster_pods_running": 0})
    assert (created["name"], created["impacts"]) == ("Migration", {CPU: 50})
    changed = client.put(
        f"{EVENTS}/{created['id']}",
        json=event(kind="pulse", ends_at=at(22).isoformat(), hypothetical=True),
    ).json()
    assert (changed["kind"], changed["hypothetical"], changed["impacts"]) == ("pulse", True, {})
    assert client.get(EVENTS, params={"cluster_id": "real-01"}).json() == [changed]
    assert client.delete(f"{EVENTS}/{created['id']}").status_code == 204
    assert client.get(EVENTS, params={"cluster_id": "real-01"}).json() == []
    assert client.delete(f"{EVENTS}/{created['id']}").status_code == 404


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"kind": "pulse"}, "needs an end"),
        ({"ends_at": at(25).isoformat()}, "has no end"),
        ({"kind": "pulse", "ends_at": at(19).isoformat()}, "after the start"),
        ({"kind": "seasonal", "ends_at": at(21).isoformat()}, "number of days"),
        ({"kind": "seasonal", "ends_at": at(28).isoformat(), "repeat_days": 7}, "starts again"),
        ({"kind": "capacity"}, "worker nodes"),
        ({"kind": "capacity", "impacts": {WORKERS: 1.5}}, "worker nodes"),
        ({"kind": "capacity", "impacts": {CPU: 10}}, "cannot change"),
        ({"impacts": {"cluster_cpu_allocatable": 10}}, "cannot change"),
        ({"starts_at": "2026-06-20T00:00:00"}, "timezone"),
        ({"name": " "}, "at least 1"),
    ],
)
def test_invalid_events_are_refused(
    client: TestClient, overrides: dict[str, Any], message: str
) -> None:
    response = client.post(EVENTS, json=event(**overrides))
    assert response.status_code == 422
    assert message in response.text


def test_a_registered_step_is_not_mistaken_for_growth(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=42, growth=1, step=(20, 80))
    [suggested] = client.get(f"{EVENTS}/suggestions", params={"cluster_id": "real-01"}).json()
    assert (suggested["kind"], suggested["ends_at"]) == ("step", None)
    assert datetime.fromisoformat(suggested["starts_at"]) == at(20)
    assert suggested["changes"][CPU] == pytest.approx(80, rel=0.1)
    # CPU usage is half of it in this data.
    assert suggested["changes"]["cluster_cpu_usage"] == pytest.approx(40, rel=0.1)

    register(client)
    assert client.get(f"{EVENTS}/suggestions", params={"cluster_id": "real-01"}).json() == []
    body = calculate(client, worker, model="huber", horizon_days=30)
    cpu = series_of(body, CPU)
    assert cpu["growth_per_day"] == pytest.approx(1, rel=0.01)
    [effect] = cpu["effects"]
    assert (effect["name"], effect["estimated"]) == ("Migration", True)
    assert effect["amount"] == pytest.approx(80, rel=0.01)
    assert cpu["level"] == pytest.approx(300 + 42 + 80, abs=0.5)
    assert cpu["without_events"]["growth_per_day"] > 2
    assert [item["name"] for item in body["events"]] == ["Migration"]
    # Memory is constant, so the event changed nothing there.
    assert series_of(body, "cluster_memory_request")["effects"][0]["amount"] == pytest.approx(
        0, abs=1
    )

    ignored = calculate(client, worker, model="huber", horizon_days=30, event_ids=[])
    plain = series_of(ignored, CPU)
    assert plain["growth_per_day"] == pytest.approx(cpu["without_events"]["growth_per_day"])
    assert (plain["effects"], plain["without_events"], ignored["events"]) == ([], None, [])


def test_what_if_is_only_used_when_chosen(client: TestClient, worker: Worker, store: Store) -> None:
    store(growth=0)
    planned = register(client, starts_at=at(38).isoformat(), hypothetical=True, impacts={CPU: 100})
    usual = calculate(client, worker, model="huber", horizon_days=30)
    assert series_of(usual, CPU)["effects"] == []
    assert usual["nodes"]["required"] == 7  # 300 of 48 usable cores

    body = calculate(client, worker, model="huber", horizon_days=30, event_ids=[planned["id"]])
    cpu = series_of(body, CPU)
    assert cpu["peak"] == pytest.approx(400, abs=0.1)
    assert (cpu["level"], cpu["level_at_end"]) == pytest.approx((300, 400), abs=0.1)
    found = {item["threshold_pct"]: item for item in cpu["crossings"]}
    # 80% of 480 cores is 384, which only the event reaches.
    assert (found[80]["peak"], datetime.fromisoformat(found[80]["peak_at"])) == ("reached", at(38))
    assert cpu["without_events"]["crossings"][1]["peak"] == "not_growing"
    # 400 cores of 60 per node with 20% headroom.
    assert (body["nodes"]["required"], body["nodes"]["additional"]) == (9, 1)
    usage = series_of(body, "cluster_cpu_usage")
    assert any("no expected change" in warning for warning in usage["warnings"])

    chart = client.get(
        f"/api/v1/forecasts/{body['id']}/chart",
        params={"metric": CPU, "history_days": 1, "max_points": 2000},
    ).json()
    start = chart["timestamps"].index(chart["origin"])
    assert chart["forecast"][start + 239 : start + 241] == pytest.approx([300, 400], abs=0.1)
    assert chart["without_events"][start + 240] == pytest.approx(300, abs=0.1)
    assert chart["without_events"][start - 1] is None


def test_planned_nodes_change_capacity(client: TestClient, worker: Worker, store: Store) -> None:
    store()
    register(client, kind="capacity", starts_at=at(10).isoformat(), impacts={WORKERS: 1})
    register(client, kind="capacity", starts_at=at(33).isoformat(), impacts={WORKERS: 2})
    body = calculate(client, worker, model="linear", horizon_days=30)
    cpu = series_of(body, CPU)
    found = {item["threshold_pct"]: item for item in cpu["crossings"]}
    # 384 cores would be reached on day 42; with ten nodes 80% is 480 cores.
    assert (found[80]["average"], cpu["capacity"]) == ("beyond_horizon", 480)
    plain = {item["threshold_pct"]: item for item in cpu["without_events"]["crossings"]}
    assert plain[80]["average"] == "reached"
    nodes = body["nodes"]
    assert (nodes["current"], nodes["planned"], nodes["required"]) == (8, 2, 9)
    assert nodes["additional"] == 0
    chart = client.get(f"/api/v1/forecasts/{body['id']}/chart", params={"metric": CPU}).json()
    assert (chart["capacity"][0], chart["capacity"][-1]) == (480, 600)


def test_events_of_another_cluster_are_refused(client: TestClient, store: Store) -> None:
    store()
    response = client.post(
        "/api/v1/forecasts", json={"cluster_id": "real-01", "event_ids": [12345]}
    )
    assert response.status_code == 422


def test_deleted_dataset_takes_events_and_tests_along(
    client: TestClient, worker: Worker, store: Store, engine: Engine
) -> None:
    store()
    register(client)
    run_test(client, worker)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM datasets"))
    assert client.get(EVENTS, params={"cluster_id": "real-01"}).json() == []
    assert client.get(TESTS).json()["total"] == 0


# Automatic choice and comparison with later measurements


def test_automatic_choice_explains_itself(client: TestClient, worker: Worker, store: Store) -> None:
    store(days=60)
    body = calculate(client, worker, model="auto", horizon_days=7)
    assert body["model"] == "auto"
    cpu = series_of(body, CPU)
    assert cpu["model"] == "linear"  # all trend models are perfect here, so the simplest
    assert cpu["selection"]["evidence"] == "sufficient"
    assert "lower than the better baseline" in cpu["selection"]["reason"]
    # Nothing beats repeating a constant.
    assert series_of(body, "cluster_memory_request")["model"] == "naive"


def test_automatic_choice_without_enough_history(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=8)
    cpu = series_of(calculate(client, worker, model="auto", horizon_days=7), CPU)
    assert (cpu["model"], cpu["selection"]["evidence"]) == ("seasonal_naive", "none")


def test_forecast_is_compared_with_what_followed(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=42, step=(35, 48))
    body = calculate(client, worker, model="linear", horizon_days=30, holdout_days=10)
    assert datetime.fromisoformat(body["origin"]) == at(32)
    accuracy = series_of(body, CPU)["accuracy"]
    # Ten days less the newest hour. The step was unknown and is missed by 48 cores.
    assert accuracy["hours"] == 239
    missed = 48 * (7 * 24 - 1) / 239
    assert accuracy["mae"] == pytest.approx(missed, rel=0.01)
    assert accuracy["bias"] == pytest.approx(-missed, rel=0.01)
    assert 0 < accuracy["wape"] < 15
    assert accuracy["coverage_95"] < 50
    chart = client.get(
        f"/api/v1/forecasts/{body['id']}/chart", params={"metric": CPU, "max_points": 2000}
    ).json()
    split = chart["timestamps"].index(chart["origin"])
    assert chart["observed"][split] is not None
    assert chart["forecast"][split] is not None
    assert not any("days old" in warning and "-" in warning for warning in body["warnings"])

    newest = calculate(client, worker, model="linear", horizon_days=7)
    assert series_of(newest, CPU)["accuracy"] is None


def test_intervals_that_failed_on_past_data_are_widened(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=70, step=(35, 60))
    body = calculate(client, worker, model="linear", horizon_days=14)
    [warning] = [text for text in series_of(body, CPU)["warnings"] if "times as wide" in text]
    assert "the 80% interval contained only" in warning


# Backtests


def test_backtest_is_stored_with_its_reasons(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=60)
    body = run_test(client, worker)
    assert (body["dataset"]["kind"], body["coverage"][CPU]) == ("real", 100)
    chosen = {(item["metric_name"], item["horizon_days"]): item for item in body["selections"]}
    assert len(chosen) == 5 * 6
    assert chosen[CPU, 7]["model"] == "linear"
    assert chosen[CPU, 7]["evidence"] == "sufficient"
    assert chosen[CPU, 30]["evidence"] == "limited"
    assert chosen[CPU, 60]["evidence"] == "none"
    assert "too short to test" in chosen[CPU, 60]["reason"]

    url = f"{TESTS}/{body['id']}/scores"
    scores = client.get(url, params={"metric": CPU, "horizon_days": 7}).json()
    by_model = {item["model"]: item for item in scores["models"]}
    assert len(by_model) == 6
    # Growth of 2 a day: a repeated week is always exactly 14 too low.
    assert by_model["seasonal_naive"]["mae"] == pytest.approx(14, abs=0.01)
    assert by_model["seasonal_naive"]["bias"] == pytest.approx(-14, abs=0.01)
    assert by_model["seasonal_naive"]["mase"] == pytest.approx(1, abs=0.01)
    assert by_model["linear"]["mae"] < 0.01
    assert by_model["linear"]["observations"] == by_model["linear"]["windows"] * 7 * 24
    [first, *_] = by_model["linear"]["tests"]
    assert datetime.fromisoformat(first["origin"]) == at(21)
    assert datetime.fromisoformat(first["last_day"]) == at(27)
    assert first["predicted"] == pytest.approx(first["actual"], abs=0.01)
    assert first["actual"] == pytest.approx(300 + 2 * 27.5, abs=0.01)

    windows = {(item["model"], item["training_days"]) for item in scores["training_windows"]}
    assert ("huber", 14) in windows
    assert ("huber", 28) in windows
    assert len({item["windows"] for item in scores["training_windows"]}) == 1

    untested = client.get(url, params={"metric": CPU, "horizon_days": 90}).json()
    assert (untested["models"], untested["training_windows"]) == ([], [])
    assert client.get(url, params={"metric": "other", "horizon_days": 7}).status_code == 404

    assert client.get(TESTS, params={"cluster_id": "real-01"}).json()["total"] == 1
    assert client.delete(f"{TESTS}/{body['id']}").status_code == 204
    assert client.get(f"{TESTS}/{body['id']}").status_code == 404


def test_backtest_needs_history_and_runs_once(client: TestClient, store: Store) -> None:
    store(days=21)
    refused = client.post(TESTS, json={"cluster_id": "real-01"})
    assert refused.status_code == 422
    assert "at least 22 days" in refused.json()["detail"]


def test_backtest_is_not_queued_twice(client: TestClient, store: Store) -> None:
    store()
    assert client.post(TESTS, json={"cluster_id": "real-01"}).status_code == 202
    assert client.post(TESTS, json={"cluster_id": "real-01"}).status_code == 409


def test_backtest_uses_events_only_when_asked(
    client: TestClient, worker: Worker, store: Store
) -> None:
    store(days=60, step=(25, 60))
    register(client, starts_at=at(25).isoformat())
    register(client, name="Later", starts_at=at(70).isoformat(), impacts={CPU: 5})

    def error(**options: Any) -> float:
        body = run_test(client, worker, **options)
        assert body["events"] == (["Migration"] if options.get("use_events", True) else [])
        scores = client.get(
            f"{TESTS}/{body['id']}/scores", params={"metric": CPU, "horizon_days": 14}
        ).json()
        linear = next(model for model in scores["models"] if model["model"] == "linear")
        # Before day 28 nobody could know the event or estimate its effect.
        later = [t["mae"] for t in linear["tests"] if datetime.fromisoformat(t["origin"]) >= at(28)]
        assert len(later) > 5
        return float(max(later))

    assert error() < 0.01
    assert error(use_events=False) > 10
