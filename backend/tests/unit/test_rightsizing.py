"""Recommendations for containers whose need is known. Tolerances: TEST_PLAN.md."""

from collections import defaultdict
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from app.analytics.rightsizing.engine import (
    MIB,
    Analysis,
    Container,
    Decision,
    Flag,
    FloatArray,
    Policy,
    Reason,
    Risk,
    analyse,
    round_cpu,
    round_memory,
)
from app.services.optimization import _container
from app.synthetic.params import ClusterParams, Scenario, SyntheticParams
from app.synthetic.simulation import simulate

HOURS = 24
POLICY = Policy()


def wave(level: float, swing: float, days: int = 28) -> FloatArray:
    """A daily cycle between level - swing and level + swing."""
    hours = np.arange(days * HOURS)
    result: FloatArray = level + swing * np.sin(hours * 2 * np.pi / HOURS)
    return result


def container(days: int = 28, **overrides: Any) -> Container:
    """Uses at most 0.4 cores of 1 and 300 MiB of 1000."""
    size = days * HOURS
    cpu, memory = wave(0.3, 0.1, days), wave(250, 50, days) * MIB
    return replace(
        Container(
            per_day=HOURS,
            cpu=cpu * 0.9,
            cpu_busiest=cpu,
            throttled=np.zeros(size),
            memory=memory * 0.9,
            memory_busiest=memory,
            restarts=np.zeros(size),
            oom_kills=np.zeros(size),
            replicas=np.full(size, 3.0),
            cpu_request=1.0,
            cpu_limit=2.0,
            memory_request=1000.0 * MIB,
            memory_limit=1200.0 * MIB,
        ),
        **overrides,
    )


def test_oversized_requests_are_lowered_to_the_need_plus_margin() -> None:
    result = analyse(container(), POLICY)
    busiest = wave(0.3, 0.1)
    assert (result.cpu.decision, result.cpu.reason) == (Decision.REDUCE, Reason.BELOW_REQUEST)
    assert result.cpu.recommended == round_cpu(float(np.percentile(busiest, 95)) * 1.2)
    # Memory is judged by its highest value, not by a percentile.
    assert result.memory.recommended == round_memory(300 * MIB * 1.2)
    assert result.replicas == 3
    assert not result.autoscaled
    statistics = result.cpu.statistics
    assert statistics is not None
    for name, percent in (("p50", 50), ("p75", 75), ("p90", 90), ("p95", 95), ("p99", 99)):
        assert getattr(statistics, name) == pytest.approx(np.percentile(busiest, percent))
    assert statistics.mean == pytest.approx(0.27)
    assert statistics.deviation == pytest.approx(busiest.std())
    assert statistics.startup is None


def test_the_margin_and_critical_namespaces_raise_the_recommendation() -> None:
    spiky = wave(0.3, 0.1)
    spiky[::30] = 0.6  # 3% of the time
    normal = analyse(container(cpu_busiest=spiky), POLICY).cpu
    generous = analyse(container(cpu_busiest=spiky), Policy(cpu_margin=1.0)).cpu
    critical = analyse(container(cpu_busiest=spiky, critical=True), POLICY).cpu
    assert normal.recommended is not None
    assert generous.recommended == pytest.approx(normal.recommended * 2 / 1.2, abs=0.02)
    assert critical.recommended == 0.72
    assert Flag.PEAKS_ABOVE in normal.flags
    assert Flag.PEAKS_ABOVE not in critical.flags


def test_more_use_than_requested_raises_the_request_and_the_limit_with_it() -> None:
    result = analyse(container(cpu_request=0.3, cpu_limit=0.45, memory_request=280.0 * MIB), POLICY)
    assert (result.cpu.decision, result.cpu.reason) == (Decision.INCREASE, Reason.ABOVE_REQUEST)
    assert result.cpu.recommended == 0.48
    assert result.cpu.recommended_limit == 0.72  # the same ratio as before
    assert (result.memory.decision, result.memory.recommended) == (
        Decision.INCREASE,
        round_memory(360 * MIB),
    )
    assert result.memory.recommended_limit is None


def test_a_small_difference_changes_nothing() -> None:
    result = analyse(container(cpu_request=0.5, memory_request=320.0 * MIB), POLICY)
    assert (result.cpu.decision, result.cpu.reason) == (Decision.KEEP, Reason.FITS)
    assert result.cpu.recommended == 0.5
    assert (result.memory.decision, result.memory.reason) == (Decision.KEEP, Reason.SMALL_MARGIN)
    assert result.memory.risk is None


def test_a_missing_request_is_added() -> None:
    result = analyse(container(cpu_request=None, memory_request=None), POLICY)
    assert (result.cpu.decision, result.cpu.reason) == (Decision.INCREASE, Reason.NO_REQUEST)
    assert result.memory.recommended == round_memory(360 * MIB)


def test_throttled_containers_are_never_reduced() -> None:
    result = analyse(container(throttled=np.full(28 * HOURS, 0.1)), POLICY).cpu
    assert (result.decision, result.reason) == (Decision.KEEP, Reason.THROTTLED)
    assert result.recommended == 1.0
    assert result.recommended_limit == 3.0


def test_killed_containers_never_get_less_memory() -> None:
    kills = np.zeros(28 * HOURS)
    kills[100] = 1
    result = analyse(container(oom_kills=kills, restarts=kills), POLICY)
    assert (result.oom_kills, result.restarts) == (1, 1)
    assert (result.memory.decision, result.memory.reason) == (Decision.KEEP, Reason.OOM_KILLS)
    assert result.memory.recommended_limit == round_memory(1500 * MIB)
    small = analyse(
        container(oom_kills=kills, restarts=kills, memory_request=300.0 * MIB), POLICY
    ).memory
    assert (small.decision, small.risk) == (Decision.INCREASE, Risk.HIGH)


def test_a_leak_gets_no_recommendation() -> None:
    hours = np.arange(28 * HOURS)
    memory = (300 + 100 * ((hours % 120) / 120) * 5) * MIB
    kills = (hours % 120 == 0).astype(float)
    result = analyse(
        container(memory=memory, memory_busiest=memory, oom_kills=kills, restarts=kills), POLICY
    ).memory
    assert (result.decision, result.reason) == (Decision.NONE, Reason.LEAK)
    assert result.recommended is None
    assert Flag.LEAK in result.flags


def test_growing_memory_is_not_reduced() -> None:
    memory = wave(250, 10) * MIB + np.linspace(0, 150, 28 * HOURS) * MIB
    result = analyse(container(memory=memory, memory_busiest=memory), POLICY).memory
    assert (result.decision, result.reason) == (Decision.KEEP, Reason.GROWING)


def test_lower_memory_limits_keep_more_room_than_requests() -> None:
    result = analyse(container(memory_limit=4000.0 * MIB), POLICY).memory
    assert result.recommended_limit == round_memory(600 * MIB)
    # Close to what is needed: leave it.
    assert analyse(container(memory_limit=700.0 * MIB), POLICY).memory.recommended_limit is None


def test_autoscaled_cpu_is_high_risk_but_memory_is_not() -> None:
    replicas = np.where(np.arange(28 * HOURS) % HOURS < 12, 2.0, 4.0)
    result = analyse(container(replicas=replicas), POLICY)
    assert result.autoscaled
    assert result.replicas == 3
    assert result.cpu.risk is Risk.HIGH
    assert Flag.AUTOSCALED not in result.memory.flags
    # One change by hand is not an autoscaler.
    once = np.where(np.arange(28 * HOURS) < 300, 2.0, 4.0)
    assert not analyse(container(replicas=once), POLICY).autoscaled


def test_recent_growth_counts_more_than_the_quiet_past() -> None:
    cpu = wave(0.2, 0.02)
    cpu[-6 * HOURS :] += 0.4
    result = analyse(container(cpu=cpu, cpu_busiest=cpu), POLICY).cpu
    assert result.recommended is not None
    assert result.recommended > 0.6 * 1.2
    assert Flag.RISING in result.flags


def test_unstable_use_is_not_a_reason_to_reduce() -> None:
    cpu = np.where(np.arange(28 * HOURS) // HOURS % 10 == 0, 0.4, 0.02)
    result = analyse(container(cpu=cpu, cpu_busiest=cpu), POLICY).cpu
    assert (result.decision, result.reason) == (Decision.NONE, Reason.UNSTABLE)


def hidden(days: int, part: slice) -> Container:
    """Nothing was measured in a part of the period."""
    whole = container(days)
    changed = {}
    for name in ("cpu", "cpu_busiest", "memory", "memory_busiest"):
        values = getattr(whole, name).copy()
        values[part] = np.nan
        changed[name] = values
    return replace(whole, **changed)


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        (container(6), Reason.SHORT_HISTORY),
        (hidden(28, slice(0, 23 * HOURS)), Reason.SHORT_HISTORY),
        (hidden(28, slice(100, 250)), Reason.LOW_COVERAGE),
        (hidden(28, slice(-30, None)), Reason.NOT_RUNNING),
        (hidden(28, slice(None)), Reason.NOT_MEASURED),
    ],
)
def test_too_little_data_gives_no_recommendation(item: Container, reason: Reason) -> None:
    result = analyse(item, POLICY)
    for advice in (result.cpu, result.memory):
        assert (advice.decision, advice.reason) == (Decision.NONE, reason)
        assert advice.recommended is None
        assert advice.risk is None


def test_a_new_container_is_measured_from_its_first_day() -> None:
    result = analyse(hidden(28, slice(0, 18 * HOURS)), POLICY)
    assert (result.days, result.coverage) == (10, 1)
    assert result.cpu.decision is Decision.REDUCE
    assert (result.cpu.risk, Flag.SHORT_PERIOD in result.cpu.flags) == (Risk.MEDIUM, True)


def test_startup_peak_is_the_use_around_a_restart() -> None:
    restarts = np.zeros(28 * HOURS)
    restarts[200] = 1
    cpu = wave(0.3, 0.1)
    cpu[201] = 0.9
    statistics = analyse(container(restarts=restarts, cpu_busiest=cpu), POLICY).cpu.statistics
    assert statistics is not None
    assert statistics.startup == 0.9


def test_quantities_are_rounded_up() -> None:
    assert [round_cpu(value) for value in (0.001, 0.12, 0.121, 1.01)] == [0.01, 0.12, 0.13, 1.05]
    assert [round_memory(value * MIB) / MIB for value in (0.1, 100.2, 257)] == [1, 101, 272]


# Ground truth of generated clusters


def generated(scenario: Scenario, **options: Any) -> list[tuple[dict[str, Any], Analysis]]:
    """The true properties of every generated container, and its analysis."""
    params = SyntheticParams(
        name="known",
        days=28,
        scenario=scenario,
        resolution_minutes=60,
        deployments=60,
        clusters=[ClusterParams(cluster_id="known")],
        **options,
    )
    simulation = simulate(params, 0)
    workloads: dict[tuple[str, str], dict[str, FloatArray]] = defaultdict(dict)
    replicas = {}
    for frame in simulation.frames:
        if frame.level != "workload":
            continue
        for item in frame.series:
            if item.metric == "namespace_created":
                continue  # belongs to no workload
            name = item.labels["workload_name"]
            if item.metric == "workload_replicas":
                replicas[name] = item.values
            else:
                workloads[name, item.labels["container"]][item.metric] = item.values
    result = []
    for truth in simulation.ground_truth["workloads"]:
        name = truth["workload"]
        metrics = workloads[name, truth["container"]]
        size = len(metrics["container_cpu_usage"])
        prepared = _container(metrics, replicas[name], size, size / 28, critical=False)
        result.append((truth, analyse(prepared, POLICY)))
    return result


def test_oversized_containers_are_found() -> None:
    found = generated(Scenario.OVER_PROVISIONED, over_allocation_pct=300, under_provisioned_pct=0)
    over = [result for truth, result in found if truth["sizing"] == "over"]
    assert len(over) > 30
    for resource in ("cpu", "memory"):
        reduced = [getattr(item, resource).decision is Decision.REDUCE for item in over]
        assert np.mean(reduced) >= 0.9, resource


def test_undersized_containers_are_found_and_never_reduced() -> None:
    found = generated(Scenario.UNDER_PROVISIONED, over_allocation_pct=15, under_provisioned_pct=50)
    under = [result for truth, result in found if truth["sizing"] == "under"]
    assert len(under) == 30
    assert np.mean([item.cpu.decision is Decision.INCREASE for item in under]) >= 0.9
    assert not any(
        advice.decision is Decision.REDUCE for item in under for advice in (item.cpu, item.memory)
    )


def test_killed_containers_with_a_leak_are_never_reduced() -> None:
    killed = [
        result
        for seed in range(5)
        for _, result in generated(Scenario.SLOW_GROWTH, seed=seed)
        if result.oom_kills
    ]
    assert len(killed) >= 10
    assert not any(item.memory.decision is Decision.REDUCE for item in killed)
