"""Scenario projection from a measured level (STATISTICAL_MODELS.md, "Application growth")."""

import pytest

from app.analytics.growth.projection import (
    CrossingStatus,
    Growth,
    Resource,
    demand_path,
    first_crossing,
    groups_that_fit,
    planning_limit,
    request_by,
)


def cpu(new_per_day: float = 0.5, closed_per_day: float = 0.0) -> Growth:
    return Growth(new_per_day=new_per_day, per_group=4.0, closed_per_day=closed_per_day)


def test_the_acceptance_case_of_the_request() -> None:
    # 320 of 500 cores, 0.5 new groups a day, 4 cores each, nothing else changes.
    path = demand_path(320, cpu(), days=365)
    assert path[0] == 320
    assert path[10] == pytest.approx(340)
    assert first_crossing(path, 500, 0.8).day == 40
    assert first_crossing(path, 500, 1.0).day == 90
    # 15 days to get a worker: request it 25 days after the measurement at the latest.
    assert request_by(first_crossing(path, 500, 0.8), lead_days=15) == 25


def test_a_threshold_already_passed_is_reported_first() -> None:
    path = demand_path(420, cpu(), days=30)
    crossing = first_crossing(path, 500, 0.8)
    assert crossing.status is CrossingStatus.EXCEEDED
    assert crossing.day == 0
    assert request_by(crossing, lead_days=15) == -15


def test_no_growth_zero_capacity_and_the_horizon_are_told_apart() -> None:
    flat = demand_path(320, cpu(new_per_day=0), days=365)
    assert first_crossing(flat, 500, 0.8).status is CrossingStatus.NOT_GROWING
    shrinking = demand_path(320, cpu(closed_per_day=1.0), days=365)
    assert first_crossing(shrinking, 500, 0.8).status is CrossingStatus.NOT_GROWING
    assert first_crossing(flat, 0, 0.8).status is CrossingStatus.NO_CAPACITY
    short = demand_path(320, cpu(), days=30)
    beyond = first_crossing(short, 500, 0.8)
    assert beyond.status is CrossingStatus.BEYOND_HORIZON
    assert beyond.day is None
    assert request_by(beyond, lead_days=15) is None


def test_capacity_that_changes_is_met_at_the_first_future_crossing() -> None:
    path = demand_path(320, cpu(), days=365)
    # 100 more cores from day 30: 80 % of 600 is 480, reached on day 80 instead of 40.
    capacity = [500.0 if day < 30 else 600.0 for day in range(366)]
    assert first_crossing(path, capacity, 0.8).day == 80


def test_closures_expansions_other_load_and_events_add_up_once() -> None:
    growth = Growth(
        new_per_day=0.5,
        per_group=4.0,
        closed_per_day=0.25,
        per_closed_group=2.0,
        expansion_per_day=0.5,
        other_per_day=-0.5,
        events=((10, 30.0), (20, -10.0)),
    )
    path = demand_path(100, growth, days=40)
    # Per day: +2 new, -0.5 closed, +0.5 expansion, -0.5 other = +1.5.
    assert path[9] == pytest.approx(100 + 9 * 1.5)
    assert path[10] == pytest.approx(100 + 10 * 1.5 + 30)
    assert path[25] == pytest.approx(100 + 25 * 1.5 + 20)


def test_an_age_profile_adds_each_group_by_its_age() -> None:
    # A group needs 1 core on its first day, 2 on its second and 4 from then on.
    growth = Growth(new_per_day=1.0, per_group=4.0, age_profile=(1.0, 2.0, 4.0))
    path = demand_path(0, growth, days=4)
    # Day 1: one group aged 0. Day 2: aged 1 and 0. Day 4: aged 3, 2, 1, 0.
    assert list(path) == pytest.approx([0, 1, 3, 7, 11])
    flat = demand_path(0, Growth(new_per_day=1.0, per_group=4.0), days=4)
    assert list(flat) == pytest.approx([0, 4, 8, 12, 16])


def test_the_planning_limit_is_the_earlier_of_threshold_and_reserve() -> None:
    # 80 % threshold, 10 % reserve: the threshold is earlier. With a 25 % reserve the reserve is.
    assert planning_limit(500, threshold_pct=80, reserve_pct=10) == pytest.approx(400)
    assert planning_limit(500, threshold_pct=80, reserve_pct=25) == pytest.approx(375)
    assert planning_limit(500, threshold_pct=80, reserve_pct=0) == pytest.approx(400)


def test_groups_that_fit_name_the_tightest_known_resource() -> None:
    resources = [
        Resource("cpu_request", present=320, capacity=500, per_group=4.0),
        Resource("memory_request", present=100, capacity=200, per_group=10.0),
        Resource("pods", present=1000, capacity=2000, per_group=None),
    ]
    fit = groups_that_fit(resources, threshold_pct=80, reserve_pct=0)
    assert fit.by_resource == {"cpu_request": 20, "memory_request": 6, "pods": None}
    assert fit.groups == 6
    assert fit.limited_by == "memory_request"
    # The pods per group are unknown, so the answer holds only if pods are not tighter.
    assert fit.conditional is True


def test_a_resource_already_over_its_limit_fits_no_group() -> None:
    fit = groups_that_fit(
        [Resource("cpu_request", present=450, capacity=500, per_group=4.0)], 80, 0
    )
    assert fit.groups == 0
    assert fit.conditional is False


def test_a_group_that_needs_nothing_does_not_limit() -> None:
    fit = groups_that_fit([Resource("ip", present=10, capacity=100, per_group=0.0)], 80, 0)
    assert fit.by_resource == {"ip": None}
    assert fit.groups is None
