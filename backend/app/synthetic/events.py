"""Operational events: their random schedule and their effect on demand and capacity."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

from app.synthetic.params import Scenario, SyntheticParams

Impact = Literal["pulse", "step", "ramp", "capacity"]


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    impact: Impact
    start_day: float
    # None for permanent effects.
    end_day: float | None = None
    # Change in demand as a fraction of the initial request.
    demand: float = 0
    # Usage multiplier while the event is active.
    usage: float = 1
    # New growth rate as a multiple of the configured one.
    growth: float = 1
    nodes: int = 0

    def active(self, days: npt.NDArray[np.float64]) -> npt.NDArray[np.bool_]:
        return (days >= self.start_day) & (days < (self.end_day or np.inf))


# kind, relative frequency
_RANDOM_KINDS: list[tuple[str, float]] = [
    ("load_test", 3),
    ("mass_deployment", 2),
    ("application_migration", 1),
    ("environment_shutdown", 1),
    ("growth_change", 1),
    ("worker_added", 1),
    ("worker_removed", 0.5),
    ("node_failure", 2),
]


def schedule(params: SyntheticParams, workers: int, rng: np.random.Generator) -> list[Event]:
    events = _scripted(params)
    count = int(rng.poisson(params.events_per_month * params.days / 30))
    weights = np.array([weight for _, weight in _RANDOM_KINDS])
    kinds = rng.choice([kind for kind, _ in _RANDOM_KINDS], size=count, p=weights / weights.sum())
    starts = np.sort(rng.uniform(0.05, 0.95, size=count)) * params.days
    nodes = workers
    for kind, start in zip(kinds, starts, strict=True):
        event = _random_event(str(kind), float(start), rng)
        if event.kind == "worker_removed" and nodes <= max(3, workers - 1):
            continue
        nodes += event.nodes
        events.append(event)
    return sorted(events, key=lambda event: event.start_day)


def _scripted(params: SyntheticParams) -> list[Event]:
    if params.scenario is Scenario.TEMPORARY_PEAKS:
        return [
            Event("load_test", "pulse", at * params.days, at * params.days + length, demand, usage)
            for at, length, demand, usage in (
                (0.3, 3, 0.2, 1.3),
                (0.55, 2, 0.3, 1.5),
                (0.8, 4, 0.2, 1.3),
            )
        ]
    if params.scenario is Scenario.PERMANENT_MIGRATION:
        return [Event("application_migration", "step", 0.6 * params.days, demand=0.2)]
    return []


def _random_event(kind: str, start: float, rng: np.random.Generator) -> Event:
    def uniform(low: float, high: float) -> float:
        return float(rng.uniform(low, high))

    match kind:
        case "load_test":
            return Event(
                kind,
                "pulse",
                start,
                start + uniform(0.2, 1.5),
                uniform(0.03, 0.1),
                uniform(1.1, 1.3),
            )
        case "mass_deployment":
            return Event(kind, "step", start, demand=uniform(0.01, 0.04))
        case "application_migration":
            return Event(kind, "step", start, demand=uniform(0.04, 0.1))
        case "environment_shutdown":
            return Event(kind, "pulse", start, start + uniform(1, 4), -uniform(0.04, 0.1))
        case "growth_change":
            return Event(kind, "ramp", start, growth=uniform(0.5, 2))
        case "worker_added":
            return Event(kind, "capacity", start, nodes=1)
        case "worker_removed":
            return Event(kind, "capacity", start, nodes=-1)
        case "node_failure":
            return Event(kind, "capacity", start, start + uniform(0.1, 1))
        case _:
            raise ValueError(kind)


def describe(event: Event, to_time: Callable[[float], str]) -> dict[str, Any]:
    return {
        "kind": event.kind,
        "impact": event.impact,
        "start": to_time(event.start_day),
        "end": None if event.end_day is None else to_time(event.end_day),
        "demand_fraction_of_initial": event.demand,
        "usage_multiplier": event.usage,
        "growth_multiplier": event.growth,
        "node_change": event.nodes,
    }
