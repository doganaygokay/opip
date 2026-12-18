from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.analytics.forecasting.backtest import Evidence
from app.analytics.forecasting.capacity import CrossingStatus
from app.analytics.forecasting.models import ForecastModel
from app.models.event import EventKind
from app.schemas.cluster import DatasetRef

# auto: test the models on past data and take the best one for every metric.
ModelChoice = ForecastModel | Literal["auto"]


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    model: ModelChoice = ForecastModel.HUBER
    horizon_days: Annotated[int, Field(ge=1, le=180)] = 30
    # Days before the newest data; everything that is stored when omitted.
    training_days: Annotated[int | None, Field(ge=1, le=4000)] = None
    # Share of every node that stays free. The setting of the cluster when omitted.
    headroom_pct: Annotated[int | None, Field(ge=0, le=90)] = None
    # Business events to take into account; all that are not hypothetical when omitted.
    event_ids: Annotated[list[int] | None, Field(max_length=100)] = None
    # Forecast from this many days ago, to compare with what has happened since.
    holdout_days: Annotated[int, Field(ge=0, le=180)] = 0


class Crossing(BaseModel):
    """When a share of the present capacity is reached. Times are null unless reached."""

    threshold_pct: int
    # With daily and weekly peaks.
    peak: CrossingStatus
    peak_at: datetime | None
    # The trend without them.
    average: CrossingStatus
    average_at: datetime | None
    # When the upper bound of the 80% interval gets there.
    earliest_at: datetime | None


class ResourceNeed(BaseModel):
    metric: str
    # Highest hour of the horizon, and the same for the upper bound of the 80% interval.
    demand: float
    demand_upper: float | None
    per_node: float
    nodes: int
    nodes_upper: int | None
    # Missing capacity at the peak, with the headroom.
    additional_capacity: float


class NodeRequirement(BaseModel):
    """Theoretical: equal nodes, no fragmentation, affinity or node failure."""

    current: int
    # Change by planned events at the end of the horizon.
    planned: int = 0
    required: int
    required_upper: int | None
    additional: int
    resources: list[ResourceNeed]


class UsedEvent(BaseModel):
    """An event as it was when the forecast was made."""

    id: int
    name: str
    kind: EventKind
    starts_at: datetime
    ends_at: datetime | None
    repeat_days: int | None
    hypothetical: bool


class EventEffect(BaseModel):
    event_id: int
    name: str
    # In the unit of the metric, per day for a change of growth.
    amount: float
    # From the history. Otherwise the amount that was stated with the event.
    estimated: bool
    # Bounds of the 95% interval of an estimate.
    low: float | None
    high: float | None


class ModelReason(BaseModel):
    evidence: Evidence
    reason: str


class WithoutEvents(BaseModel):
    """The same model on the measurements as they are, without any event."""

    level: float
    peak: float
    growth_per_day: float
    crossings: list[Crossing]


class Accuracy(BaseModel):
    """The forecast compared with what has been measured since."""

    hours: int
    until: datetime
    mae: float
    wape: float | None
    # Positive: the forecast was too high.
    bias: float
    # Percent of the measurements inside the interval.
    coverage_80: float | None
    coverage_95: float | None


class ForecastSeriesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metric_name: str
    unit: str
    model: ForecastModel
    # Why this model, if it was chosen automatically.
    selection: ModelReason | None
    current: float
    capacity: float | None
    # Averages at the origin and at the end of the horizon, without daily and weekly peaks.
    level: float
    level_at_end: float
    # Highest hour of the horizon.
    peak: float
    growth_per_day: float
    # Bounds of the 95% interval.
    growth_low: float | None
    growth_high: float | None
    effects: list[EventEffect]
    without_events: WithoutEvents | None
    accuracy: Accuracy | None
    coverage_pct: float
    interval_days: int
    crossings: list[Crossing]
    warnings: list[str]


class ForecastSummary(BaseModel):
    id: UUID
    cluster_id: str
    display_name: str
    dataset: DatasetRef
    model: ModelChoice
    horizon_days: int
    headroom_pct: int
    training_start: datetime
    origin: datetime
    created_at: datetime
    warnings: list[str]


class ForecastDetail(ForecastSummary):
    nodes: NodeRequirement | None
    events: list[UsedEvent]
    series: list[ForecastSeriesRead]


class ForecastChart(BaseModel):
    """Averages per bucket. Null: not measured, not forecast, or no interval."""

    metric_name: str
    unit: str
    origin: datetime
    bucket_seconds: int
    timestamps: list[datetime]
    observed: list[float | None]
    capacity: list[float | None]
    fitted: list[float | None]
    forecast: list[float | None]
    # The forecast without any event, where events changed it.
    without_events: list[float | None]
    lower_80: list[float | None]
    upper_80: list[float | None]
    lower_95: list[float | None]
    upper_95: list[float | None]
