"""When demand reaches a share of capacity, and how many nodes it needs."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import ceil

import numpy as np

from app.analytics.forecasting.events import FloatArray
from app.analytics.forecasting.models import Forecast

# Growth below this share of the level per day is rounding, not growth.
NEGLIGIBLE_GROWTH = 1e-6


class CrossingStatus(StrEnum):
    EXCEEDED = "exceeded"  # already at the present level
    REACHED = "reached"  # within the horizon
    BEYOND_HORIZON = "beyond_horizon"  # growing, but not within the horizon
    NOT_GROWING = "not_growing"


@dataclass(frozen=True)
class Crossing:
    status: CrossingStatus
    # Hours after the origin; only when reached.
    hour: int | None = None


def _first(values: FloatArray, limit: float | FloatArray) -> int | None:
    above = np.flatnonzero(values >= limit)
    return int(above[0]) if len(above) else None


def _crossing(
    present: float, path: FloatArray, limit: float, future: FloatArray, growing: bool, changes: bool
) -> Crossing:
    if present >= limit:
        return Crossing(CrossingStatus.EXCEEDED)
    # Without growth only an event can carry demand to the limit.
    hour = _first(path, future) if growing or changes else None
    if hour is not None:
        return Crossing(CrossingStatus.REACHED, hour)
    return Crossing(CrossingStatus.BEYOND_HORIZON if growing else CrossingStatus.NOT_GROWING)


@dataclass(frozen=True)
class ThresholdCrossings:
    # The first hour at which the forecast, with its daily and weekly peaks, reaches the limit.
    peak: Crossing
    # The same for the trend alone, the average over the week.
    average: Crossing
    # First hour at which the upper bound of the 80% interval reaches the limit.
    earliest_hour: int | None


def crossings(
    result: Forecast, limit: float, future: FloatArray | None = None
) -> ThresholdCrossings:
    """The limit today, and at every hour of the horizon if planned events change the capacity."""
    fit = result.fit
    ahead = np.full(len(result.values), limit) if future is None else future
    growing = fit.growth > NEGLIGIBLE_GROWTH * abs(fit.present_level)
    changes = fit.has_planned_events or future is not None
    peak = _crossing(fit.present_peak(), result.values, limit, ahead, growing, changes)
    trend = fit.trend(np.arange(len(result.values)))
    average = _crossing(fit.present_level, trend, limit, ahead, growing, changes)
    uncertain = peak.status in (CrossingStatus.REACHED, CrossingStatus.BEYOND_HORIZON)
    return ThresholdCrossings(peak, average, _first(result.upper[80], ahead) if uncertain else None)


@dataclass(frozen=True)
class NodeNeed:
    """Nodes for the peak demand of one resource."""

    demand: float
    per_node: float
    nodes: int


def nodes_needed(
    demand: Mapping[str, float], per_node: Mapping[str, float], headroom_pct: float
) -> dict[str, NodeNeed]:
    """For every resource, the equal nodes that hold its demand and leave the headroom free."""
    usable = 1 - headroom_pct / 100
    return {
        resource: NodeNeed(
            amount,
            per_node[resource],
            # Rounding first: 8.000000000000002 nodes are 8 nodes.
            ceil(round(amount / (per_node[resource] * usable), 9)),
        )
        for resource, amount in demand.items()
    }
