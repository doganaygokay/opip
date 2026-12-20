from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models import MetricLevel


class SeriesStatistics(BaseModel):
    """Calculated from single measurements, not from the points of the chart."""

    average: float
    minimum: float
    maximum: float
    latest: float


class HistorySeries(BaseModel):
    cluster_id: str
    display_name: str
    kind: Literal["synthetic", "real"]
    metric: str
    node: str | None
    # cores, bytes or count; ratio for a metric divided by another one.
    unit: str
    # One entry per timestamp of the response. Null: nothing was measured in that period.
    average: list[float | None]
    minimum: list[float | None]
    maximum: list[float | None]
    statistics: SeriesStatistics


class MetricHistory(BaseModel):
    level: MetricLevel
    # The requested period, limited to the time for which there is data. Null without data.
    start: datetime | None
    end: datetime | None
    interval_seconds: int | None
    # Equal to interval_seconds when every point is one measurement.
    bucket_seconds: int | None
    timestamps: list[datetime]
    # Metrics that were not measured in the period are absent.
    series: list[HistorySeries]


class NodeState(BaseModel):
    node: str
    # Only worker nodes count towards capacity; the others are shown for the health of the cluster.
    role: Literal["control-plane", "infra", "worker", "other"]
    # removed: silent for more than a day while other nodes still report.
    status: Literal["ready", "not_ready", "removed", "unknown"]
    last_seen: datetime
    # Values of the newest observation of this node. Metrics without a current value are absent.
    values: dict[str, float]
