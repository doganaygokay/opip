"""What a business event does to demand over time."""

from dataclasses import dataclass, replace
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


class ShapeKind(StrEnum):
    PULSE = "pulse"  # 1 while it lasts
    STEP = "step"  # 1 from the start on
    RAMP = "ramp"  # days since the start: a change of growth


@dataclass(frozen=True)
class Shape:
    """Times are days after the origin of the forecast, so the past is negative."""

    kind: ShapeKind
    start: float
    end: float | None = None
    # A pulse comes back after this many days.
    repeat_days: int | None = None

    def at(self, hours: IntArray) -> FloatArray:
        since = (hours + 0.5) / 24 - self.start
        length = np.inf if self.end is None else self.end - self.start
        if self.kind is ShapeKind.RAMP:
            return np.clip(since, 0, length)
        within = since % self.repeat_days if self.repeat_days else since
        active: FloatArray = ((since >= 0) & (within < length)).astype(np.float64)
        return active

    def shifted(self, days: float) -> "Shape":
        end = None if self.end is None else self.end + days
        return replace(self, start=self.start + days, end=end)


@dataclass(frozen=True)
class Event:
    id: int
    name: str
    shape: Shape
    # Expected change of one metric, per day for a ramp. None when nobody stated it.
    amount: float | None


@dataclass(frozen=True)
class Effect:
    """An event as it entered a forecast."""

    event: Event
    amount: float
    # Estimated from the history, otherwise as stated with the event.
    estimated: bool
    # 95% interval of an estimated amount.
    low: float | None = None
    high: float | None = None

    def at(self, hours: IntArray) -> FloatArray:
        return self.amount * self.event.shape.at(hours)


def known_at(events: tuple[Event, ...], days_before: int) -> tuple[Event, ...]:
    """The events as somebody could have known them that many days before the origin.

    Events that started later are left out, and so is every stated amount: it may have been written
    down after the fact. An event that was still going on has no known end.
    """
    result = []
    for event in events:
        shape = event.shape.shifted(days_before)
        if shape.start >= 0:
            continue
        if shape.end is not None and shape.end > 0:
            kind = ShapeKind.STEP if shape.kind is ShapeKind.PULSE else shape.kind
            shape = Shape(kind, shape.start)
        result.append(replace(event, shape=shape, amount=None))
    return tuple(result)
