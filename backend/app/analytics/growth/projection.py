"""Demand of a resource under a growth scenario, and when it reaches a share of capacity.

Days count from the newest measurement, never from today: stale data is not moved forward.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from math import floor

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

# Rounding before comparing: 400.00000000000006 cores are 400 cores.
_DIGITS = 9


class CrossingStatus(StrEnum):
    EXCEEDED = "exceeded"  # at the newest measurement already
    REACHED = "reached"  # within the horizon
    BEYOND_HORIZON = "beyond_horizon"  # growing, but not within the horizon
    NOT_GROWING = "not_growing"  # zero or negative net growth
    NO_CAPACITY = "no_capacity"  # nothing to fill
    NO_DATA = "no_data"  # no rate known


@dataclass(frozen=True)
class Crossing:
    status: CrossingStatus
    # Days after the newest measurement; 0 when exceeded, None when not reached.
    day: int | None = None


@dataclass(frozen=True)
class Growth:
    """A scenario for one resource, in its unit. Each part is added once (STATISTICAL_MODELS.md)."""

    new_per_day: float
    # What one whole group needs, with all of its environments: environments are not added again.
    per_group: float
    closed_per_day: float = 0.0
    # What a closed group frees; the same as a new one unless given.
    per_closed_group: float | None = None
    # Change of the groups that exist, per day: new environments and their growth.
    expansion_per_day: float = 0.0
    # Change of the load outside the groups, per day.
    other_per_day: float = 0.0
    # Planned events: day and net change from that day on.
    events: tuple[tuple[int, float], ...] = ()
    # Optional: what a group needs on each day of its age; the last value holds afterwards.
    age_profile: tuple[float, ...] | None = field(default=None)


def demand_path(present: float, growth: Growth, days: int) -> FloatArray:
    """Demand on days 0 to `days`; day 0 is the newest measurement."""
    horizon = np.arange(days + 1, dtype=np.float64)
    if growth.age_profile:
        profile = np.asarray(growth.age_profile, dtype=np.float64)
        ages = np.minimum(np.arange(days), len(profile) - 1)
        # A group that arrived k days ago is aged k - 1; all arrivals added up.
        added = np.concatenate(([0.0], np.cumsum(profile[ages]))) * growth.new_per_day
    else:
        added = horizon * growth.new_per_day * growth.per_group
    closed = growth.per_group if growth.per_closed_group is None else growth.per_closed_group
    path = (
        present
        + added
        - horizon * growth.closed_per_day * closed
        + horizon * (growth.expansion_per_day + growth.other_per_day)
    )
    for day, change in growth.events:
        path[horizon >= day] += change
    return path


def first_crossing(
    path: FloatArray, capacity: float | Sequence[float] | FloatArray, share: float
) -> Crossing:
    """The first day demand reaches `share` of the capacity of that day."""
    limit = np.broadcast_to(np.asarray(capacity, dtype=np.float64), path.shape) * share
    if limit[0] <= 0:
        return Crossing(CrossingStatus.NO_CAPACITY)
    above = np.flatnonzero(np.round(path, _DIGITS) >= np.round(limit, _DIGITS))
    if len(above) and above[0] == 0:
        return Crossing(CrossingStatus.EXCEEDED, 0)
    if len(above):
        return Crossing(CrossingStatus.REACHED, int(above[0]))
    growing = round(float(path[-1] - path[0]), _DIGITS) > 0
    return Crossing(CrossingStatus.BEYOND_HORIZON if growing else CrossingStatus.NOT_GROWING)


def request_by(crossing: Crossing, lead_days: int) -> int | None:
    """Latest day to ask for more capacity: negative means the request is late already."""
    return None if crossing.day is None else crossing.day - lead_days


def planning_limit(capacity: float, threshold_pct: float, reserve_pct: float) -> float:
    """The earlier of the planning threshold and the safety reserve: the reserve is taken once."""
    return min(capacity * threshold_pct / 100, capacity * (1 - reserve_pct / 100))


@dataclass(frozen=True)
class Resource:
    name: str
    present: float
    capacity: float
    # None: not known, so the answer holds only if this resource is not the tightest.
    per_group: float | None


@dataclass(frozen=True)
class Fit:
    # Whole groups that fit below the planning limit; None when not limited or not known.
    by_resource: dict[str, int | None]
    groups: int | None
    limited_by: str | None
    conditional: bool


def groups_that_fit(resources: Sequence[Resource], threshold_pct: float, reserve_pct: float) -> Fit:
    by_resource: dict[str, int | None] = {}
    unknown = False
    for item in resources:
        if item.per_group is None:
            unknown = True
            by_resource[item.name] = None
        elif item.per_group <= 0:
            by_resource[item.name] = None
        else:
            room = planning_limit(item.capacity, threshold_pct, reserve_pct) - item.present
            by_resource[item.name] = max(0, floor(round(room / item.per_group, _DIGITS)))
    known = {name: count for name, count in by_resource.items() if count is not None}
    if not known:
        return Fit(by_resource, None, None, unknown)
    limited_by = min(known, key=lambda name: known[name])
    return Fit(by_resource, known[limited_by], limited_by, unknown and known[limited_by] > 0)
