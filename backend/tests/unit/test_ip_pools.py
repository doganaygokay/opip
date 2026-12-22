"""EgressIP pools: address sets, occupancy and rates (STATISTICAL_MODELS.md, "EgressIP pools")."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.growth.ippool import (
    AddressSet,
    InvalidPoolError,
    PoolDefinition,
    Snapshot,
    days_to,
    flows,
    limit_count,
    occupancy,
    threshold_days,
    usable,
)
from app.analytics.growth.projection import CrossingStatus

T0 = datetime(2026, 11, 1, tzinfo=UTC)


def pool(**changes: object) -> PoolDefinition:
    values: dict[str, object] = {
        "cidrs": ("192.0.2.0/24",),
        "ranges": ("192.0.2.10-192.0.2.69", "192.0.2.60-192.0.2.109"),
    } | changes
    return PoolDefinition(**values)  # type: ignore[arg-type]


def addresses(first: int, count: int, prefix: str = "192.0.2.") -> set[str]:
    return {f"{prefix}{item}" for item in range(first, first + count)}


def snapshot(day: float, requested: set[str], assigned: dict[str, str] | None = None) -> Snapshot:
    return Snapshot(
        taken_at=T0 + timedelta(days=day),
        requested=frozenset(requested),
        assigned=assigned if assigned is not None else dict.fromkeys(requested, "worker-0"),
    )


def test_overlapping_ranges_count_once_and_reservations_come_off() -> None:
    assert usable(pool()).size == 100
    assert usable(pool(reserved=("192.0.2.10-192.0.2.19",))).size == 90
    assert usable(pool(excluded=("192.0.2.100/30",), other_systems=("192.0.2.50",))).size == 95


def test_the_acceptance_case_of_the_request() -> None:
    definition = pool(reserved=("192.0.2.10-192.0.2.19",))
    capacity = usable(definition)
    # 70 used today; in 30 days 18 were given and 6 returned.
    before = addresses(20, 58)
    after = (before - addresses(20, 6)) | addresses(78, 18)
    assert len(after) == 70
    states = [snapshot(0, before), snapshot(30, after)]
    flow = flows(states, capacity)
    assert (flow.given, flow.returned, flow.days) == (18, 6, 30)
    assert flow.net_per_day == pytest.approx(0.4)
    now = occupancy(states[-1], capacity)
    assert (now.capacity, now.occupied, now.free) == (90, 70, 20)
    days = {pct: threshold_days(now, flow.net_per_day, pct) for pct in (80, 90, 100)}
    assert {pct: item.day for pct, item in days.items()} == {80: 5, 90: 28, 100: 50}
    # 90 % is the planning threshold, 14 days to get a new block: ask after 14 days at the latest.
    assert days[90].day is not None
    assert days[90].day - 14 == 14


def test_large_blocks_are_never_expanded_in_memory() -> None:
    block = AddressSet.parse(["10.0.0.0/8"])
    assert block.size == 2**24
    v6 = AddressSet.parse(["2001:db8::/32"])
    assert v6.size == 2**96
    assert v6.family == 6
    assert "2001:db8::1" in v6


def test_invalid_definitions_are_refused_with_a_reason() -> None:
    with pytest.raises(InvalidPoolError, match="outside"):
        usable(pool(ranges=("192.0.2.250-198.51.100.5",)))
    with pytest.raises(InvalidPoolError, match="start"):
        usable(pool(ranges=("192.0.2.70-192.0.2.10",)))
    with pytest.raises(InvalidPoolError, match="family"):
        usable(pool(ranges=("2001:db8::1-2001:db8::9",)))
    with pytest.raises(InvalidPoolError, match="not an address"):
        usable(pool(ranges=("192.0.2.300",)))
    with pytest.raises(InvalidPoolError, match="at least one"):
        usable(pool(ranges=()))
    # Network and broadcast are not taken off blindly: only what is listed.
    assert usable(pool(ranges=("192.0.2.0/24",))).size == 256


def test_requested_assigned_and_status_only_addresses_are_kept_apart() -> None:
    capacity = usable(pool())
    state = Snapshot(
        taken_at=T0,
        requested=frozenset({"192.0.2.10", "192.0.2.11", "192.0.2.12"}),
        assigned={"192.0.2.10": "worker-0", "192.0.2.13": "worker-1"},
    )
    now = occupancy(state, capacity)
    assert now.requested == 3
    assert now.assigned == 2
    assert now.requested_not_assigned == 2
    assert now.status_only == 1
    # Requested but not assigned is still taken: it cannot be handed out again.
    assert now.occupied == 4


def test_a_shared_address_counts_once_and_a_node_change_is_no_allocation() -> None:
    capacity = usable(pool())
    shared = {"192.0.2.10", "192.0.2.11"}
    first = snapshot(0, shared, {"192.0.2.10": "worker-0", "192.0.2.11": "worker-0"})
    moved = snapshot(1, shared, {"192.0.2.10": "worker-2", "192.0.2.11": "worker-0"})
    assert occupancy(first.merged(moved), capacity).occupied == 2
    flow = flows([first, moved], capacity)
    assert (flow.given, flow.returned) == (0, 0)


def test_addresses_outside_the_pool_or_reserved_are_anomalies() -> None:
    capacity = usable(pool(reserved=("192.0.2.10-192.0.2.19",)))
    state = snapshot(0, {"192.0.2.15", "192.0.2.30", "198.51.100.7"})
    now = occupancy(state, capacity)
    assert now.occupied == 1
    assert now.outside == ("192.0.2.15", "198.51.100.7")


def test_incomplete_snapshots_are_skipped_and_a_single_one_gives_no_rate() -> None:
    capacity = usable(pool())
    partial = Snapshot(
        taken_at=T0 + timedelta(days=5), requested=frozenset(), assigned={}, complete=False
    )
    states = [snapshot(0, addresses(10, 10)), partial, snapshot(10, addresses(10, 12))]
    flow = flows(states, capacity)
    # The incomplete list is no mass release: the complete ends are compared.
    assert (flow.given, flow.returned, flow.days, flow.pairs) == (2, 0, 10, 1)
    single = flows([snapshot(0, addresses(10, 10))], capacity)
    assert single.net_per_day is None
    assert single.days == 0


def test_late_and_repeated_snapshots_do_not_change_the_result() -> None:
    capacity = usable(pool())
    a, b, c = (
        snapshot(0, addresses(10, 5)),
        snapshot(5, addresses(10, 8)),
        snapshot(9, addresses(12, 7)),
    )
    in_order = flows([a, b, c], capacity)
    assert flows([c, a, b, b, a], capacity) == in_order


def test_a_pool_that_grows_is_no_allocation_and_returns_are_counted() -> None:
    small = usable(pool(ranges=("192.0.2.10-192.0.2.59",)))
    large = usable(pool())
    states = [snapshot(0, addresses(10, 20)), snapshot(10, addresses(10, 15))]
    flow = flows(states, large)
    assert (flow.given, flow.returned) == (0, 5)
    assert flow.net_per_day == pytest.approx(-0.5)
    assert occupancy(states[-1], small).capacity == 50
    assert occupancy(states[-1], large).capacity == 100


def test_zero_growth_and_an_empty_pool_are_explained() -> None:
    capacity = usable(pool())
    now = occupancy(snapshot(0, addresses(10, 10)), capacity)
    assert threshold_days(now, 0.0, 80).status is CrossingStatus.NOT_GROWING
    assert threshold_days(now, -0.2, 80).status is CrossingStatus.NOT_GROWING
    assert threshold_days(now, None, 80).status is CrossingStatus.NO_DATA
    full = occupancy(snapshot(0, addresses(10, 95)), capacity)
    assert threshold_days(full, 0.4, 90).status is CrossingStatus.EXCEEDED
    empty = occupancy(snapshot(0, set()), AddressSet.parse([]))
    assert threshold_days(empty, 0.4, 80).status is CrossingStatus.NO_CAPACITY


def test_two_clusters_on_one_shared_pool_use_the_union() -> None:
    capacity = usable(pool())
    first = snapshot(0, addresses(10, 10))
    second = snapshot(0, addresses(15, 10))
    assert occupancy(first.merged(second), capacity).occupied == 15


def test_a_pool_that_grows_later_moves_the_threshold_day() -> None:
    def at_90(capacity: int) -> int:
        return limit_count(capacity, 90, 0)

    flat = [90] * 366
    assert days_to(70, 0.4, flat, at_90).day == 28
    # 10 more addresses from day 20: 90 % of 100 is 90, reached on day 50.
    grown = [90 if day < 20 else 100 for day in range(366)]
    assert days_to(70, 0.4, grown, at_90).day == 50
    assert days_to(70, 0.4, flat[:10], at_90).status is CrossingStatus.BEYOND_HORIZON
    assert days_to(81, 0.4, flat, at_90).status is CrossingStatus.EXCEEDED


def test_the_reserve_and_the_threshold_are_not_taken_twice() -> None:
    assert limit_count(90, 90, 0) == 81
    assert limit_count(90, 90, 5) == 81
    assert limit_count(90, 90, 20) == 72
