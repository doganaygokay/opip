"""Remaining group capacity (ADR 017) against hand calculations, the acceptance example included."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.growth import remaining
from app.analytics.growth.remaining import Classified, Group

GIB = 1024**3
NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)
ALLOCATABLE: dict[remaining.ResourceName, float | None] = {
    "cpu": 200,
    "memory": 500 * GIB,
    "pods": 2000,
}
LOAD: dict[remaining.ResourceName, float | None] = {"cpu": 100, "memory": 260 * GIB, "pods": 1000}


def days_ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


def group(
    name: str,
    age: float | None,
    *,
    namespaces: int = 3,
    cpu: float = 0,
    memory: float = 0,
    pods: float = 0,
    reference: tuple[float, float, float] | None = None,
    limits: bool = True,
) -> Group:
    """`cpu`, `memory`, `pods`: current request values; `reference`: the means of the period."""
    current = {"cpu_request": cpu, "memory_request": memory, "pods": pods}
    current |= {"cpu_usage": cpu, "memory_usage": memory, "cpu_limit": cpu, "memory_limit": memory}
    means = {}
    if reference is not None:
        cpu_mean, memory_mean, pods_mean = reference
        means = {
            "cpu_request": (cpu_mean, 720),
            "memory_request": (memory_mean, 720),
            "pods": (pods_mean, 720),
            "cpu_usage": (cpu_mean / 2, 720),
            "memory_usage": (memory_mean / 2, 720),
            "cpu_limit": (cpu_mean * 2, 720),
            "memory_limit": (memory_mean * 2, 720),
        }
    return Group(
        name=name,
        opened=None if age is None else days_ago(age),
        namespaces=namespaces,
        current=current,
        reference=means,
        limits_defined=limits,
    )


# Two mature groups: means 4 cores, 8 GiB and 20 pods, 3.5 namespaces a group.
MATURE = [
    group("shop", 200, namespaces=3, reference=(3, 6 * GIB, 15)),
    group("pay", 90, namespaces=4, reference=(5, 10 * GIB, 25)),
]
# Three young groups without a deployment yet: each needs the whole average, 12 cores, 24 GiB and
# 60 pods together. Their current load is part of LOAD already.
YOUNG = [group(name, 5) for name in ("new-a", "new-b", "new-c")]


def classified(groups: list[Group], maturity_days: int = 30) -> Classified:
    return remaining.classify(groups, NOW, maturity_days)


def request(groups: list[Group], safety_pct: float = 20) -> remaining.Scenario:
    return remaining.scenario(
        "request",
        allocatable=ALLOCATABLE,
        load=LOAD,
        classified=classified(groups),
        safety_pct=safety_pct,
    )


def test_the_acceptance_example_leaves_room_for_12_groups_limited_by_cpu() -> None:
    result = request(MATURE + YOUNG)
    assert (result.groups, result.namespaces, result.limited_by) == (12, 42, ("cpu",))
    cpu, memory, pods = result.resources
    assert (cpu.budget, memory.budget, pods.budget) == (160, 400 * GIB, 1600)
    assert (cpu.extra, memory.extra, pods.extra) == (12, 24 * GIB, 60)
    assert (cpu.remaining, memory.remaining, pods.remaining) == (48, 116 * GIB, 540)
    assert (cpu.average, memory.average, pods.average) == (4, 8 * GIB, 20)
    assert (cpu.fits, memory.fits, pods.fits) == (12, 14, 27)


def test_without_a_safety_margin_22_groups_fit() -> None:
    result = request(MATURE + YOUNG, safety_pct=0)
    assert (result.groups, result.namespaces) == (22, 77)
    assert [item.fits for item in result.resources] == [22, 27, 47]


def test_a_group_exactly_as_old_as_the_threshold_is_mature() -> None:
    exact = group("exact", 30)
    younger = group("younger", 30 - 1 / 86_400)  # one second short
    found = classified([exact, younger])
    assert found.mature == (exact,) and found.young == (younger,)


def test_a_group_is_as_old_as_its_oldest_namespace_and_counts_with_all_of_them() -> None:
    # dev 90, test 60 and uat 10 days old: the group is 90 days old and mature at 30 days, with its
    # three namespaces; uat gets no age filter of its own.
    opened = min(days_ago(90), days_ago(60), days_ago(10))
    mixed = Group("mixed", opened, 3, {}, {"cpu_request": (6, 720)})
    found = classified([mixed])
    assert found.mature == (mixed,)
    assert remaining.namespaces_per_group(found.mature) == 3


def test_each_young_group_needs_only_what_it_lacks() -> None:
    # Average 4 cores: one at 1 core needs 3, one at 6 cores needs 0 and does not lower the other.
    young = [group("small", 5, cpu=1), group("big", 5, cpu=6)]
    cpu = request(MATURE + young).resources[0]
    assert cpu.extra == 3
    assert cpu.remaining == 160 - 100 - 3
    assert cpu.fits == 14


def test_without_young_groups_nothing_is_set_aside() -> None:
    result = request(MATURE)
    assert [item.extra for item in result.resources] == [0, 0, 0]
    assert [item.fits for item in result.resources] == [15, 17, 30]
    assert (result.groups, result.namespaces) == (15, 53)  # 15 x 3.5 = 52.5, half up


def test_without_mature_groups_there_is_no_number() -> None:
    result = request(YOUNG)
    assert result.groups is None and result.namespaces is None
    assert "no_mature_groups" in result.problems
    assert {item.problem for item in result.resources} == {"no_reference"}


def test_groups_without_a_creation_time_are_apart_and_change_nothing() -> None:
    unknown = group("unknown", None, cpu=50)
    found = classified(MATURE + YOUNG + [unknown])
    assert found.unknown == (unknown,)
    assert request(MATURE + YOUNG + [unknown]).groups == 12


def test_an_exceeded_budget_gives_zero_and_shows_the_shortfall() -> None:
    result = remaining.scenario(
        "request",
        allocatable=ALLOCATABLE,
        load={"cpu": 155, "memory": 260 * GIB, "pods": 1000},
        classified=classified(MATURE + YOUNG),
        safety_pct=20,
    )
    cpu = result.resources[0]
    assert cpu.remaining == 160 - 155 - 12  # -7: 7 cores short
    assert cpu.fits == 0 and result.groups == 0 and result.limited_by == ("cpu",)


def test_a_missing_measurement_gives_no_number_for_that_kind_only() -> None:
    result = remaining.scenario(
        "request",
        allocatable={"cpu": 200, "memory": None, "pods": 2000},
        load=LOAD,
        classified=classified(MATURE + YOUNG),
        safety_pct=20,
    )
    assert result.groups is None and "no_capacity:memory" in result.problems
    cpu = result.resources[0]
    assert cpu.fits == 12  # the valid results stay


def test_undefined_limits_are_never_zero() -> None:
    # A mature group without limits leaves the limit reference; a young one leaves the limit
    # scenario without a number, while request still has one.
    unlimited_mature = group("open", 120, reference=(100, 100 * GIB, 100), limits=False)
    groups = MATURE + YOUNG + [unlimited_mature]
    found = classified(groups)
    assert remaining.reference(found.mature, "limit", "cpu").mean == 8  # (6 + 10) / 2
    assert remaining.reference(found.mature, "limit", "cpu").groups == 2
    unlimited_young = group("new-open", 3, limits=False)

    def run(kind: remaining.Kind) -> remaining.Scenario:
        return remaining.scenario(
            kind,
            allocatable=ALLOCATABLE,
            load=LOAD,
            classified=classified(MATURE + YOUNG + [unlimited_young]),
            safety_pct=20,
        )

    assert run("limit").groups is None
    assert "undefined_limits:cpu" in run("limit").problems
    assert run("request").groups is not None


def test_a_zero_average_gives_no_number() -> None:
    idle = [group("idle", 100, reference=(0, 8 * GIB, 20))]
    result = request(idle)
    assert result.groups is None and "zero_average:cpu" in result.problems


def test_a_tie_lists_every_limiting_resource() -> None:
    # CPU allows 12; memory budget made to allow 12 as well.
    result = remaining.scenario(
        "request",
        allocatable={"cpu": 200, "memory": 475 * GIB, "pods": 2000},  # budget 380 GiB
        load=LOAD,
        classified=classified(MATURE + YOUNG),
        safety_pct=20,
    )
    assert result.groups == 12 and result.limited_by == ("cpu", "memory")


def test_kinds_use_their_own_values() -> None:
    # Usage means are half the requests, limits twice: 2 cores and 8 cores a group.
    usage = remaining.scenario(
        "usage",
        allocatable=ALLOCATABLE,
        load={"cpu": 40, "memory": 100 * GIB, "pods": 1000},
        classified=classified(MATURE + YOUNG),
        safety_pct=20,
    )
    cpu = usage.resources[0]
    assert (cpu.average, cpu.extra, cpu.remaining, cpu.fits) == (2, 6, 114, 57)


def test_the_maturity_threshold_alone_moves_groups() -> None:
    groups = MATURE + YOUNG
    assert len(classified(groups, maturity_days=30).mature) == 2
    assert len(classified(groups, maturity_days=100).mature) == 1  # pay is 90 days old
    assert len(classified(groups, maturity_days=1).mature) == 5


def test_safety_margin_is_checked() -> None:
    with pytest.raises(ValueError, match="below 100"):
        request(MATURE, safety_pct=100)


def test_current_values_count_idle_namespaces_as_zero_and_missing_usage_as_missing() -> None:
    metrics = {"cpu_usage": "usage", "cpu_request": "request", "pods": "replicas"}
    values = {
        ("a-dev", "replicas"): 2.0,
        ("a-dev", "usage"): 1.5,
        ("a-dev", "request"): 2.0,
        # Scaled to zero: no container is measured.
        ("a-test", "replicas"): 0.0,
        # Created, nothing deployed yet: no values at all.
        ("b-dev", "replicas"): 3.0,
        ("b-dev", "request"): 1.0,
    }

    def current(names: list[str]) -> dict[str, float]:
        return remaining.group_current(
            names, values, metrics, replicas="replicas", measured_only={"usage"}
        )

    assert current(["a-dev", "a-test", "a-uat"]) == {
        "cpu_usage": 1.5,
        "cpu_request": 2.0,
        "pods": 2.0,
    }
    # b-dev runs pods without measured usage: usage is missing, the rest is known.
    assert current(["a-dev", "b-dev"]) == {"cpu_request": 3.0, "pods": 5.0}
