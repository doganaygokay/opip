"""What a group uses: concurrent totals first, statistics afterwards."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.growth.consumption import (
    Samples,
    group_totals,
    namespace_totals,
    summarise,
    typical,
)

T0 = datetime(2026, 12, 1, tzinfo=UTC)
STEP = timedelta(minutes=15)


def at(index: int) -> datetime:
    return T0 + index * STEP


def test_replicas_times_the_value_per_replica_are_added_up() -> None:
    per_replica = {
        ("ns-dev", "a", "app"): {at(0): 0.4},
        ("ns-dev", "b", "app"): {at(0): 0.2},
    }
    replicas = {("ns-dev", "a"): {at(0): 2.0}, ("ns-dev", "b"): {at(0): 3.0}}
    totals = namespace_totals(per_replica, replicas)
    assert totals["ns-dev"][at(0)] == pytest.approx(1.4)


def test_containers_of_one_workload_add_up_but_pods_are_counted_once() -> None:
    per_replica = {("ns-dev", "a", "app"): {at(0): 0.3}, ("ns-dev", "a", "proxy"): {at(0): 0.1}}
    replicas = {("ns-dev", "a"): {at(0): 2.0}}
    assert namespace_totals(per_replica, replicas)["ns-dev"][at(0)] == pytest.approx(0.8)
    pods = namespace_totals(None, replicas)
    assert pods["ns-dev"][at(0)] == pytest.approx(2.0)


def test_a_value_without_its_replica_count_is_missing_not_zero() -> None:
    per_replica = {("ns-dev", "a", "app"): {at(0): 0.4, at(1): 0.4}}
    replicas = {("ns-dev", "a"): {at(0): 2.0}}
    totals = namespace_totals(per_replica, replicas)
    assert totals["ns-dev"] == {at(0): pytest.approx(0.8)}


def test_peaks_at_different_hours_are_not_added() -> None:
    namespaces = {
        "web-dev": {at(0): 10.0, at(1): 0.0},
        "web-test": {at(0): 0.0, at(1): 10.0},
    }
    totals = group_totals(namespaces)
    assert totals == {at(0): 10.0, at(1): 10.0}
    stats = summarise(totals, expected=2)
    assert stats.maximum == 10
    # Adding the maximum of each environment would have given 20.
    assert sum(max(values.values()) for values in namespaces.values()) == 20


def test_a_missing_environment_sample_drops_that_moment_and_the_coverage() -> None:
    namespaces = {
        "web-dev": {at(0): 1.0, at(1): 1.0, at(2): 1.0, at(3): 1.0},
        "web-test": {at(0): 2.0, at(1): 2.0, at(3): 2.0},
    }
    totals = group_totals(namespaces)
    assert sorted(totals) == [at(0), at(1), at(3)]
    stats = summarise(totals, expected=4)
    assert stats.samples == 3
    assert stats.coverage == pytest.approx(0.75)


def test_an_environment_counts_only_while_it_exists() -> None:
    # web-test appears at the third moment: before it there was nothing to miss.
    namespaces = {
        "web-dev": {at(0): 1.0, at(1): 1.0, at(2): 1.0},
        "web-test": {at(2): 2.0},
    }
    assert group_totals(namespaces) == {at(0): 1.0, at(1): 1.0, at(2): 3.0}


def test_statistics_of_a_group() -> None:
    totals = {at(index): float(value) for index, value in enumerate([1, 2, 3, 4, 10])}
    stats = summarise(totals, expected=5)
    assert stats.mean == pytest.approx(4)
    assert stats.median == pytest.approx(3)
    assert stats.p90 == pytest.approx(7.6)
    assert stats.p95 == pytest.approx(8.8)
    assert stats.maximum == 10
    assert (stats.samples, stats.coverage) == (5, 1.0)
    empty = summarise({}, expected=5)
    assert empty.mean is None
    assert empty.samples == 0
    assert empty.coverage == 0


def test_groups_weigh_the_same_whatever_their_number_of_samples() -> None:
    big = summarise({at(index): 10.0 for index in range(100)}, expected=100)
    small = summarise({at(0): 2.0}, expected=100)
    idle = summarise({at(index): 0.0 for index in range(10)}, expected=10)
    none = summarise({}, expected=10)
    result = typical([big, small, idle, none])
    # Equal weight: (10 + 2 + 0) / 3, not weighted by the 111 samples.
    assert result.mean == pytest.approx(4)
    assert result.median == pytest.approx(2)
    assert (result.groups, result.measured_empty, result.without_data) == (3, 1, 1)


def test_samples_of_a_series_are_kept_as_given() -> None:
    samples: Samples = {at(0): 1.0}
    assert summarise(samples, expected=1).samples == 1
