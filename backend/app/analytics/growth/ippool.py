"""EgressIP pools as sets of address intervals, so a /8 or an IPv6 block never fills memory.

All sets of one calculation belong to one pool and one address family (STATISTICAL_MODELS.md).
"""

import bisect
import ipaddress
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import pairwise
from math import ceil

from app.analytics.growth.projection import Crossing, CrossingStatus

_DIGITS = 9


class InvalidPoolError(ValueError):
    """A pool definition that cannot be used; the message says why."""


def _address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    try:
        return ipaddress.ip_address(text.strip())
    except ValueError as error:
        raise InvalidPoolError(f"{text.strip()} is not an address") from error


def _interval(text: str) -> tuple[int, int, int]:
    """Family, first and last address of a CIDR, a start-end range or one address."""
    text = text.strip()
    if "/" in text:
        try:
            network = ipaddress.ip_network(text, strict=True)
        except ValueError as error:
            raise InvalidPoolError(f"{text} is not a network address with a prefix") from error
        return network.version, int(network.network_address), int(network.broadcast_address)
    if "-" in text:
        first_text, last_text = text.split("-", 1)
        first, last = _address(first_text), _address(last_text)
        if first.version != last.version:
            raise InvalidPoolError(f"{text} mixes address families")
        if int(first) > int(last):
            raise InvalidPoolError(f"The start of {text} comes after its end")
        return first.version, int(first), int(last)
    single = _address(text)
    return single.version, int(single), int(single)


def _merged(intervals: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    result: list[tuple[int, int]] = []
    for first, last in sorted(intervals):
        if result and first <= result[-1][1] + 1:
            result[-1] = (result[-1][0], max(result[-1][1], last))
        else:
            result.append((first, last))
    return tuple(result)


@dataclass(frozen=True)
class AddressSet:
    family: int | None = None
    intervals: tuple[tuple[int, int], ...] = ()

    @classmethod
    def parse(cls, items: Iterable[str]) -> "AddressSet":
        family: int | None = None
        intervals: list[tuple[int, int]] = []
        for item in items:
            version, first, last = _interval(item)
            if family is not None and version != family:
                raise InvalidPoolError(f"{item.strip()} is of another address family")
            family = version
            intervals.append((first, last))
        return cls(family, _merged(intervals))

    @property
    def size(self) -> int:
        return sum(last - first + 1 for first, last in self.intervals)

    def _same_family(self, other: "AddressSet") -> None:
        if self.family and other.family and self.family != other.family:
            raise InvalidPoolError(f"IPv{other.family} addresses in an IPv{self.family} pool")

    def union(self, other: "AddressSet") -> "AddressSet":
        self._same_family(other)
        return AddressSet(self.family or other.family, _merged(self.intervals + other.intervals))

    def difference(self, other: "AddressSet") -> "AddressSet":
        self._same_family(other)
        result: list[tuple[int, int]] = []
        for first, last in self.intervals:
            start = first
            for cut_first, cut_last in other.intervals:
                if cut_last < start or cut_first > last:
                    continue
                if cut_first > start:
                    result.append((start, cut_first - 1))
                start = max(start, cut_last + 1)
                if start > last:
                    break
            if start <= last:
                result.append((start, last))
        return AddressSet(self.family, tuple(result))

    def covers(self, other: "AddressSet") -> bool:
        return other.difference(self).size == 0

    def contains_int(self, version: int, value: int) -> bool:
        if version != self.family:
            return False
        index = bisect.bisect_right(self.intervals, (value, float("inf"))) - 1
        return index >= 0 and self.intervals[index][0] <= value <= self.intervals[index][1]

    def __contains__(self, text: object) -> bool:
        if not isinstance(text, str):
            return False
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return False
        return self.contains_int(address.version, int(address))


@dataclass(frozen=True)
class PoolDefinition:
    """What the user entered. Only what is listed is taken off: no network or broadcast rule."""

    ranges: tuple[str, ...]
    cidrs: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    reserved: tuple[str, ...] = ()
    other_systems: tuple[str, ...] = ()


def usable(pool: PoolDefinition) -> AddressSet:
    """U: the included ranges minus excluded, reserved and otherwise allocated addresses."""
    if not pool.ranges:
        raise InvalidPoolError("A pool needs at least one included range")
    included = AddressSet.parse(pool.ranges)
    if pool.cidrs:
        networks = AddressSet.parse(pool.cidrs)
        if networks.family != included.family:
            raise InvalidPoolError("The ranges and the networks are of another address family")
        if not networks.covers(included):
            raise InvalidPoolError("An included range lies outside the egress networks of the pool")
    result = included
    for items in (pool.excluded, pool.reserved, pool.other_systems):
        result = result.difference(AddressSet.parse(items))
    return result


@dataclass(frozen=True)
class Snapshot:
    """EgressIP objects at one moment: requested in spec, and assigned to a node in status."""

    taken_at: datetime
    requested: frozenset[str]
    # Address to node. A node change is not a new allocation.
    assigned: Mapping[str, str] = field(default_factory=dict)
    # False for a partial list, failed paging or lost access: never read as releases.
    complete: bool = True

    def taken(self) -> set[str]:
        return set(self.requested) | set(self.assigned)

    def merged(self, other: "Snapshot") -> "Snapshot":
        """Clusters that share one pool: the union of their unique addresses."""
        return Snapshot(
            max(self.taken_at, other.taken_at),
            self.requested | other.requested,
            {**self.assigned, **other.assigned},
            self.complete and other.complete,
        )


def _normal(text: str) -> tuple[int, int] | None:
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    return address.version, int(address)


def _inside(addresses: Iterable[str], pool: AddressSet) -> set[tuple[int, int]]:
    found = (_normal(item) for item in addresses)
    return {item for item in found if item is not None and pool.contains_int(*item)}


@dataclass(frozen=True)
class Occupancy:
    capacity: int  # C = |U|
    occupied: int  # O_t = |U & (requested | assigned)|
    requested: int
    assigned: int
    requested_not_assigned: int
    status_only: int
    # Addresses seen outside U: outside the pool, excluded or reserved. Shown as anomalies.
    outside: tuple[str, ...]

    @property
    def free(self) -> int:
        return self.capacity - self.occupied


def occupancy(state: Snapshot, pool: AddressSet) -> Occupancy:
    requested = _inside(state.requested, pool)
    assigned = _inside(state.assigned, pool)
    outside = sorted(item for item in state.taken() if item not in pool)
    return Occupancy(
        capacity=pool.size,
        occupied=len(requested | assigned),
        requested=len(requested),
        assigned=len(assigned),
        requested_not_assigned=len(requested - assigned),
        status_only=len(assigned - requested),
        outside=tuple(outside),
    )


@dataclass(frozen=True)
class Flow:
    """Addresses given and returned between complete snapshots. A lower bound: what came and went
    between two snapshots is not seen."""

    given: int
    returned: int
    days: float
    pairs: int

    @property
    def net_per_day(self) -> float | None:
        return (self.given - self.returned) / self.days if self.days > 0 else None


def flows(states: Iterable[Snapshot], pool: AddressSet) -> Flow:
    """Late and repeated snapshots are put in order and counted once."""
    by_time = {state.taken_at: state for state in states if state.complete}
    ordered = [by_time[moment] for moment in sorted(by_time)]
    given = returned = pairs = 0
    days = 0.0
    for before, after in pairwise(ordered):
        old, new = _inside(before.taken(), pool), _inside(after.taken(), pool)
        given += len(new - old)
        returned += len(old - new)
        days += (after.taken_at - before.taken_at).total_seconds() / 86400
        pairs += 1
    return Flow(given, returned, days, pairs)


def threshold_count(capacity: int, pct: float) -> int:
    return ceil(round(capacity * pct / 100, _DIGITS))


def threshold_days(now: Occupancy, net_per_day: float | None, pct: float) -> Crossing:
    """Days until `pct` of the pool is taken at a constant net rate."""
    if now.capacity <= 0:
        return Crossing(CrossingStatus.NO_CAPACITY)
    limit = threshold_count(now.capacity, pct)
    if now.occupied >= limit:
        return Crossing(CrossingStatus.EXCEEDED, 0)
    if net_per_day is None:
        return Crossing(CrossingStatus.NO_DATA)
    if net_per_day <= 0:
        return Crossing(CrossingStatus.NOT_GROWING)
    return Crossing(
        CrossingStatus.REACHED, ceil(round((limit - now.occupied) / net_per_day, _DIGITS))
    )


def limit_count(capacity: int, planning_pct: float, reserve_pct: float) -> int:
    """The planning limit in addresses: the earlier of the threshold and the reserve, taken once."""
    reserve = threshold_count(capacity, reserve_pct) if reserve_pct > 0 else 0
    return min(threshold_count(capacity, planning_pct), capacity - reserve)


def days_to(
    occupied: int,
    net_per_day: float | None,
    capacities: Sequence[int],
    limit: Callable[[int], int],
) -> Crossing:
    """First day the taken addresses reach `limit(capacity of that day)`. `capacities` holds one
    value per day from day 0; a pool that grows later moves the limit on that day."""
    if not capacities or capacities[0] <= 0:
        return Crossing(CrossingStatus.NO_CAPACITY)
    if occupied >= limit(capacities[0]):
        return Crossing(CrossingStatus.EXCEEDED, 0)
    if net_per_day is None:
        return Crossing(CrossingStatus.NO_DATA)
    if net_per_day <= 0:
        return Crossing(CrossingStatus.NOT_GROWING)
    for day, capacity in enumerate(capacities):
        if round(occupied + net_per_day * day, _DIGITS) >= limit(capacity):
            return Crossing(CrossingStatus.REACHED, day)
    return Crossing(CrossingStatus.BEYOND_HORIZON)
