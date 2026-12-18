from datetime import datetime, timedelta
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    model_validator,
)

from app.ingestion.catalog import FORECAST_TARGETS, WORKERS
from app.models.event import EventKind


class EventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: Annotated[str | None, Field(max_length=2000)] = None
    kind: EventKind
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    repeat_days: Annotated[int | None, Field(ge=1, le=366)] = None
    # Metric to its expected change in the unit of the metric, per day for a ramp. May be left out
    # for past events, whose effect is estimated. Capacity events change cluster_workers_total.
    impacts: dict[str, FiniteFloat] = {}
    hypothetical: bool = False

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("The end must be after the start")
        if self.kind in (EventKind.PULSE, EventKind.SEASONAL) and not self.ends_at:
            raise ValueError("This type of event needs an end")
        if self.kind is EventKind.STEP and self.ends_at:
            raise ValueError("A permanent change has no end; choose a temporary one instead")
        if (self.kind is EventKind.SEASONAL) != (self.repeat_days is not None):
            raise ValueError("Recurring events, and only those, need a number of days to repeat")
        if (
            self.repeat_days
            and self.ends_at
            and self.ends_at - self.starts_at >= timedelta(days=self.repeat_days)
        ):
            raise ValueError("A recurring event must end before it starts again")
        allowed = {WORKERS} if self.kind is EventKind.CAPACITY else set(FORECAST_TARGETS)
        if unknown := set(self.impacts) - allowed:
            raise ValueError(f"This type of event cannot change {', '.join(sorted(unknown))}")
        self.impacts = {metric: value for metric, value in self.impacts.items() if value}
        if self.kind is EventKind.CAPACITY:
            nodes = self.impacts.get(WORKERS)
            if not nodes or nodes != int(nodes):
                raise ValueError("State how many worker nodes are added or removed")
        return self


class EventRead(BaseModel):
    id: int
    cluster_id: str
    name: str
    description: str | None
    kind: EventKind
    starts_at: datetime
    ends_at: datetime | None
    repeat_days: int | None
    impacts: dict[str, float]
    hypothetical: bool


class EventSuggestion(BaseModel):
    """Days that stand out and belong to no registered event."""

    kind: EventKind
    starts_at: datetime
    # Null for a lasting change.
    ends_at: datetime | None
    # Metric to the size of the change.
    changes: dict[str, float]
