"""The generator must be realistic, internally consistent and reproducible."""

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from app.models.enums import MetricLevel
from app.synthetic.params import ClusterParams, Scenario, SyntheticParams
from app.synthetic.presets import Preset, presets
from app.synthetic.simulation import (
    YOUNG_MIN_DAYS,
    YOUNG_SHARE,
    Simulation,
    group_of,
    simulate,
)

END = datetime(2026, 6, 1, tzinfo=UTC)
Floats = npt.NDArray[np.float64]


def make_params(**overrides: Any) -> SyntheticParams:
    values: dict[str, Any] = {
        "name": "test",
        "days": 28,
        "end_at": END,
        "resolution_minutes": 60,
        "deployments": 12,
        "events_per_month": 0,
        "peaks_per_month": 0,
        "missing_pct": 0,
        "clusters": [ClusterParams(cluster_id="c-1")],
    }
    return SyntheticParams(**(values | overrides))


def cluster_values(simulation: Simulation) -> dict[str, Floats]:
    return {s.metric: s.values for s in simulation.frames[0].series}


def frame_sum(simulation: Simulation, level: MetricLevel, metric: str) -> Floats:
    frame = next(f for f in simulation.frames if f.level is level)
    return np.nansum([s.values for s in frame.series if s.metric == metric], axis=0)


@pytest.mark.parametrize("preset", presets(), ids=lambda p: p.scenario.value)
def test_every_scenario_is_consistent(preset: Preset) -> None:
    params = preset.params.model_copy(update={"end_at": END, "missing_pct": 0})
    for index in range(len(params.clusters)):
        simulation = simulate(params, index)
        values = cluster_values(simulation)
        for frame in simulation.frames:
            for series in frame.series:
                assert not np.any(series.values < 0), series.metric

        node = MetricLevel.NODE
        assert np.allclose(
            frame_sum(simulation, node, "node_cpu_usage"), values["cluster_cpu_usage"]
        )
        assert np.array_equal(
            frame_sum(simulation, node, "node_pods"), values["cluster_pods_running"]
        )
        assert np.all(
            frame_sum(simulation, node, "node_cpu_request") <= values["cluster_cpu_request"] + 1e-6
        )
        for usage, capacity in (
            ("node_cpu_request", "node_cpu_allocatable"),
            ("node_cpu_usage", "node_cpu_allocatable"),
            ("node_memory_request", "node_memory_allocatable"),
            ("node_memory_usage", "node_memory_allocatable"),
            ("node_pods", "node_pods_max"),
        ):
            by_metric = [
                [s.values for s in simulation.frames[1].series if s.metric == name]
                for name in (usage, capacity)
            ]
            for used, available in zip(*by_metric, strict=True):
                assert np.nanmax(used - available) <= 1, usage


def test_workloads_are_part_of_the_cluster() -> None:
    params = make_params(workload_resolution_minutes=60)
    simulation = simulate(params, 0)
    frame = next(f for f in simulation.frames if f.level is MetricLevel.WORKLOAD)
    # Namespace creation times belong to no workload.
    series = [s for s in frame.series if s.metric != "namespace_created"]
    by_key = {(s.metric, s.labels["workload_name"]): s.values for s in series}
    names = {s.labels["workload_name"] for s in series}
    values = cluster_values(simulation)
    for container, cluster in (
        ("container_cpu_usage", "cluster_cpu_usage"),
        ("container_cpu_request", "cluster_cpu_request"),
        ("container_memory_working_set", "cluster_memory_working_set"),
    ):
        # A young namespace has no values before it was created (missing, so counted as nothing).
        total = sum(
            np.nan_to_num(by_key[container, n] * by_key["workload_replicas", n]) for n in names
        )
        assert np.all(total < values[cluster])
        assert np.all(total > 0.1 * values[cluster])


def test_same_seed_gives_the_same_data_and_another_seed_does_not() -> None:
    first, second = simulate(make_params(), 0), simulate(make_params(), 0)
    other = simulate(make_params(seed=43), 0)
    assert first.ground_truth == second.ground_truth
    for a, b in zip(first.frames, second.frames, strict=True):
        for x, y in zip(a.series, b.series, strict=True):
            assert np.array_equal(x.values, y.values, equal_nan=True)
    assert not np.array_equal(
        cluster_values(first)["cluster_cpu_usage"], cluster_values(other)["cluster_cpu_usage"]
    )


@pytest.mark.parametrize("growth", [2.0, 0.0, -2.0])
def test_request_follows_the_configured_growth(growth: float) -> None:
    cluster = ClusterParams(cluster_id="c-1", cpu_growth_per_day=growth)
    simulation = simulate(make_params(noise=0, deployments=0, clusters=[cluster]), 0)
    request = cluster_values(simulation)["cluster_cpu_request"]
    slope = np.polyfit(np.arange(len(request)) / 24, request, 1)[0]
    assert slope == pytest.approx(growth, abs=0.05)
    assert simulation.ground_truth["resources"]["cpu"]["growth_per_day_at_end"] == growth


def test_requests_change_in_steps_and_usage_continuously() -> None:
    values = cluster_values(simulate(make_params(deployments=0, resolution_minutes=15), 0))
    assert np.mean(np.diff(values["cluster_cpu_request"]) == 0) > 0.8
    assert np.mean(np.diff(values["cluster_cpu_usage"]) == 0) < 0.01


def test_seasonality_follows_local_working_hours() -> None:
    params = make_params(timezone="Europe/Istanbul", noise=0, deployments=0)
    usage = cluster_values(simulate(params, 0))["cluster_cpu_usage"]
    days = usage.reshape(28, 24)
    weekdays = np.array([(END.weekday() - 28 + day) % 7 for day in range(28)])
    assert int(days[weekdays < 5].mean(axis=0).argmax()) == 11  # 14:00 in Istanbul (UTC+3)
    assert days[weekdays == 5].mean() < 0.75 * days[weekdays < 5].mean()


def test_permanent_migration_is_a_lasting_step() -> None:
    simulation = simulate(make_params(scenario=Scenario.PERMANENT_MIGRATION, deployments=0), 0)
    request = cluster_values(simulation)["cluster_cpu_request"]
    at = int(0.6 * len(request))
    assert request[at + 5] - request[at - 5] == pytest.approx(0.2 * 280, rel=0.15)
    assert request[-1] > request[at]
    event = simulation.ground_truth["events"][0]
    assert (event["impact"], event["end"]) == ("step", None)


def test_temporary_peaks_do_not_change_the_underlying_level() -> None:
    simulation = simulate(make_params(scenario=Scenario.TEMPORARY_PEAKS), 0)
    assert [e["impact"] for e in simulation.ground_truth["events"]] == ["pulse"] * 3
    cpu = simulation.ground_truth["resources"]["cpu"]
    assert cpu["level_at_end"] == pytest.approx(280 + 1.2 * 28, abs=0.1)


def test_crossing_date_is_exact_for_known_growth() -> None:
    # Capacity 480 cores, 80% = 384. From 280 at 2 cores a day: day 52.
    cluster = ClusterParams(cluster_id="c-1", cpu_growth_per_day=2)
    truth = simulate(make_params(clusters=[cluster]), 0).ground_truth
    crossing = datetime.fromisoformat(truth["resources"]["cpu"]["threshold_crossings"]["80"])
    start = datetime.fromisoformat(truth["history_start"])
    assert (crossing - start).total_seconds() / 86_400 == pytest.approx(52, abs=0.05)


def test_no_crossing_date_without_growth() -> None:
    cluster = ClusterParams(cluster_id="c-1", cpu_growth_per_day=0)
    truth = simulate(make_params(clusters=[cluster]), 0).ground_truth
    assert truth["resources"]["cpu"]["threshold_crossings"]["80"] is None


def test_demand_above_capacity_leaves_pods_pending() -> None:
    cluster = ClusterParams(cluster_id="c-1", cpu_request=470, cpu_growth_per_day=3)
    values = cluster_values(simulate(make_params(clusters=[cluster]), 0))
    assert values["cluster_pods_pending"][0] >= 0
    assert values["cluster_pods_pending"][-1] > 0


def test_missing_share_is_respected_and_recorded() -> None:
    simulation = simulate(make_params(missing_pct=10), 0)
    values = np.concatenate([s.values for s in simulation.frames[0].series])
    assert np.isnan(values).mean() == pytest.approx(0.1, abs=0.02)
    assert any(a["kind"] == "monitoring_gap" for a in simulation.ground_truth["anomalies"])


def test_over_and_under_provisioned_workloads_are_in_the_ground_truth() -> None:
    params = make_params(deployments=30, over_allocation_pct=200, under_provisioned_pct=20)
    truth = simulate(params, 0).ground_truth["workloads"]
    over = [w for w in truth if w["sizing"] == "over"]
    under = [w for w in truth if w["sizing"] == "under"]
    assert over and under
    assert all(w["cpu_usage_mean"] < 0.5 * w["cpu_request"] for w in over)
    assert all(w["cpu_usage_mean"] > 0.9 * w["cpu_request"] for w in under)


def test_active_active_imbalance_changes_usage_not_requests() -> None:
    preset = next(p for p in presets() if p.scenario is Scenario.ACTIVE_ACTIVE_IMBALANCE)
    params = preset.params.model_copy(update={"end_at": END, "events_per_month": 0})
    busy, quiet = (cluster_values(simulate(params, index)) for index in (0, 1))
    assert np.nanmean(busy["cluster_cpu_usage"]) > 1.8 * np.nanmean(quiet["cluster_cpu_usage"])
    assert np.nanmean(busy["cluster_cpu_request"]) < 1.2 * np.nanmean(quiet["cluster_cpu_request"])


def test_every_namespace_has_one_creation_time() -> None:
    simulation = simulate(make_params(days=60, workload_resolution_minutes=60), 0)
    frame = next(f for f in simulation.frames if f.level is MetricLevel.WORKLOAD)
    created = {
        s.labels["namespace"]: s.values for s in frame.series if s.metric == "namespace_created"
    }
    workloads = {s.labels["namespace"] for s in frame.series if s.metric == "workload_replicas"}
    assert set(created) == workloads
    start = simulation.start.timestamp()
    young = {g["group"] for g in simulation.ground_truth["young_groups"]}
    for namespace, values in created.items():
        present = values[~np.isnan(values)]
        # Constant for the whole life; at most two years before the first day, unless young.
        assert len(set(present.tolist())) == 1
        if group_of(namespace) not in young:
            assert start - 730 * 86_400 <= present[0] < start


def test_young_groups_open_late_and_deploy_after_their_namespaces_exist() -> None:
    params = make_params(days=60, workload_resolution_minutes=60)
    simulation = simulate(params, 0)
    young = simulation.ground_truth["young_groups"]
    frame = next(f for f in simulation.frames if f.level is MetricLevel.WORKLOAD)
    groups = {group_of(s.labels["namespace"]) for s in frame.series}
    assert len(young) == round(YOUNG_SHARE * len(groups)) >= 1
    end = simulation.start + timedelta(days=params.days)
    times = np.array(
        [simulation.start + timedelta(hours=h) for h in range(params.days * 24)], dtype=object
    )
    for group in young:
        opened = datetime.fromisoformat(group["opened"])
        assert end - timedelta(days=25) <= opened <= end - timedelta(days=3)
        members = [s for s in frame.series if group_of(s.labels["namespace"]) == group["group"]]
        created = min(np.nanmin(s.values) for s in members if s.metric == "namespace_created")
        # The ground truth gives whole seconds.
        assert abs(created - opened.timestamp()) <= 1
        for series in members:
            first = times[~np.isnan(series.values)][0]
            # Nothing before the namespace existed, as the collector drops it.
            assert first.timestamp() >= created
            if series.metric == "workload_replicas" and group["first_deployment"]:
                deployed = datetime.fromisoformat(group["first_deployment"])
                running = times[np.nan_to_num(series.values) > 0]
                assert running.size == 0 or running[0] >= deployed - timedelta(hours=1)
            elif series.metric == "workload_replicas":
                assert np.nansum(series.values) == 0


def test_short_histories_have_no_young_groups() -> None:
    simulation = simulate(make_params(days=YOUNG_MIN_DAYS - 1), 0)
    assert simulation.ground_truth["young_groups"] == []
