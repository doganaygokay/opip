"""Namespace lifecycles, rates and room (STATISTICAL_MODELS.md, "Namespace capacity"). Every
expected value is worked out by hand in the comments."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.growth.namespaces import (
    Inventory,
    Life,
    closings,
    group_openings,
    inventory,
    openings,
    rate,
    room,
)
from app.analytics.growth.projection import CrossingStatus, Resource

NEWEST = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
QUARTER = timedelta(minutes=15)


def day(offset: float) -> datetime:
    return NEWEST + timedelta(days=offset)


def life(name: str, created: float, first: float = -20, last: float = 0) -> Life:
    return Life(name, day(created), day(first), day(last))


def test_a_namespace_missing_from_the_newest_moment_has_ended() -> None:
    found = inventory(
        [
            life("a-dev", -100),
            # Last seen one interval before the newest moment: the batch after it lacked it.
            Life("b-dev", day(-90), day(-20), NEWEST - QUARTER),
            # Less than an interval before: still there (moments of one batch may differ a little).
            Life("c-dev", day(-80), day(-19), NEWEST - timedelta(minutes=14)),
        ],
        QUARTER,
    )
    assert found is not None
    assert found.newest == NEWEST
    assert found.since == day(-20)
    assert [item.namespace for item in found.current] == ["a-dev", "c-dev"]
    assert [item.namespace for item in found.closed] == ["b-dev"]
    assert inventory([], QUARTER) is None


def test_a_name_created_again_is_a_second_life() -> None:
    found = inventory([life("a-dev", -300, last=-10), life("a-dev", -9, first=-9)], QUARTER)
    assert found is not None
    assert [item.created for item in found.closed] == [day(-300)]
    assert [item.created for item in found.current] == [day(-9)]


def test_a_rate_counts_days_without_events_and_only_the_covered_days() -> None:
    events = [day(-90), day(-30), day(-29), day(0), day(-60)]
    # 30 days: from day -30 (not included) to day 0 (included): -29 and 0, 2 events in 30 days.
    found = rate(events, NEWEST, 30, day(-1000))
    assert (found.events, found.covered_days) == (2, 30)
    assert found.per_day == pytest.approx(2 / 30)
    assert found.complete
    # The source starts 15 days back: 1 event (day 0) in 15 covered days, not in 30.
    partial = rate(events, NEWEST, 30, day(-15))
    assert (partial.events, partial.covered_days) == (1, 15)
    assert partial.per_day == pytest.approx(1 / 15)
    assert not partial.complete
    # Nothing covered: no rate rather than zero.
    assert rate(events, NEWEST, 30, NEWEST).per_day is None
    # A covered window without events is a real zero.
    assert rate([], NEWEST, 30, day(-100)).per_day == 0


def test_openings_start_at_the_oldest_creation_time() -> None:
    found = inventory(
        [life("a-dev", -300), life("b-dev", -200), life("c-dev", -100), life("d-dev", -10)],
        QUARTER,
    )
    assert found is not None
    # 365 days, but the known history starts 300 days back with a-dev: 3 openings in 300 days.
    year = openings(found, 365)
    assert (year.events, year.covered_days, year.complete) == (3, 300, False)
    assert year.per_day == pytest.approx(0.01)
    # 30 days: d-dev, 1 in 30.
    month = openings(found, 30)
    assert (month.events, month.covered_days, month.complete) == (1, 30, True)
    assert month.per_day == pytest.approx(1 / 30)


def test_namespaces_that_closed_later_still_count_as_openings() -> None:
    found = inventory([life("a-dev", -300), life("b-dev", -20, last=-5)], QUARTER)
    assert found is not None
    assert openings(found, 30).events == 1


def test_closings_count_only_while_the_inventory_runs() -> None:
    found = inventory(
        [
            life("a-dev", -300, first=-20),
            life("b-dev", -200, first=-20, last=-5),
            life("c-dev", -100, first=-20, last=-15),
        ],
        QUARTER,
    )
    assert found is not None
    # The inventory began 20 days back: 2 closings in 20 days, whatever the window.
    month = closings(found, 30)
    assert (month.events, month.covered_days, month.complete) == (2, 20, False)
    assert month.per_day == pytest.approx(0.1)
    week = closings(found, 7)
    assert (week.events, week.covered_days, week.complete) == (1, 7, True)


def test_a_group_opens_with_its_first_environment() -> None:
    found = inventory(
        [
            life("shop-dev", -50),
            life("shop-test", -5),  # a new environment, not a new group
            life("pay-dev", -20),
            life("old-dev", -400),
        ],
        QUARTER,
    )
    assert found is not None
    groups = {
        "shop": ["shop-dev", "shop-test"],
        "pay": ["pay-dev"],
        "old": ["old-dev"],
        "unknown": ["never-seen-dev"],  # no creation time: left out, never guessed
    }
    # Firsts: -50, -20, -400. In 30 days only pay: 1 in 30.
    month = group_openings(found, groups, 30)
    assert (month.events, month.covered_days) == (1, 30)
    # In 365 days from -400: shop and pay, 2 in 365.
    year = group_openings(found, groups, 365)
    assert (year.events, year.covered_days) == (2, 365)
    assert group_openings(found, {"unknown": ["x-dev"]}, 30).per_day is None


def cpu(present: float = 320, per_namespace: float | None = 2.0) -> Resource:
    return Resource("cpu_request", present, 500, per_namespace)


def test_namespaces_that_fit_and_the_day_the_limit_is_reached() -> None:
    # 500 cores, 320 requested, limit 80 % = 400: 80 cores of room, 2 per namespace = 40 fit.
    # 0.5 new namespaces a day = 1 core a day: 400 on day 80, 500 on day 180.
    found = room(cpu(), threshold_pct=80, reserve_pct=0, opened_per_day=0.5, closed_per_day=0)
    assert found.limit == 400
    assert found.fits == 40
    assert (found.planning.status, found.planning.day) == (CrossingStatus.REACHED, 80)
    assert (found.full.status, found.full.day) == (CrossingStatus.REACHED, 180)


def test_closings_slow_the_net_growth() -> None:
    # 0.5 opened and 0.1 closed a day: 0.4 x 2 = 0.8 cores a day; 80 / 0.8 = 100, 180 / 0.8 = 225.
    found = room(cpu(), threshold_pct=80, reserve_pct=0, opened_per_day=0.5, closed_per_day=0.1)
    assert found.planning.day == 100
    assert found.full.day == 225
    balanced = room(cpu(), threshold_pct=80, reserve_pct=0, opened_per_day=0.1, closed_per_day=0.1)
    assert balanced.planning.status is CrossingStatus.NOT_GROWING
    assert balanced.fits == 40


def test_the_reserve_is_taken_once_with_the_threshold() -> None:
    # Limit = min(90 % of 500, 500 - 25 %) = min(450, 375) = 375: 55 cores, 27 whole namespaces.
    found = room(cpu(), threshold_pct=90, reserve_pct=25, opened_per_day=0.5, closed_per_day=0)
    assert found.limit == 375
    assert found.fits == 27
    # 55 cores at 1 a day.
    assert found.planning.day == 55


def test_a_limit_passed_already_and_unknown_parts() -> None:
    passed = room(cpu(420), threshold_pct=80, reserve_pct=0, opened_per_day=0.5, closed_per_day=0)
    assert passed.fits == 0
    assert (passed.planning.status, passed.planning.day) == (CrossingStatus.EXCEEDED, 0)
    # No measured namespace size: neither the count nor the day is known.
    unsized = room(
        cpu(per_namespace=None),
        threshold_pct=80,
        reserve_pct=0,
        opened_per_day=0.5,
        closed_per_day=0,
    )
    assert unsized.fits is None
    assert unsized.planning.status is CrossingStatus.NO_DATA
    # No opening rate: the count is known, the day is not.
    no_rate = room(cpu(), threshold_pct=80, reserve_pct=0, opened_per_day=None, closed_per_day=0)
    assert no_rate.fits == 40
    assert no_rate.planning.status is CrossingStatus.NO_DATA
    empty = room(
        Resource("pods", 0, 0, 1.0),
        threshold_pct=80,
        reserve_pct=0,
        opened_per_day=0.5,
        closed_per_day=0,
    )
    assert empty.planning.status is CrossingStatus.NO_CAPACITY


def test_an_empty_inventory_is_not_built() -> None:
    assert inventory([], QUARTER) is None
    assert Inventory(NEWEST, NEWEST, (), ()).current == ()
