from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.analytics.forecasting.backtest import Evidence
from app.analytics.forecasting.models import ForecastModel
from app.schemas.cluster import DatasetRef


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    # Let the models separate registered events that had started before each test.
    use_events: bool = True


class ModelSelection(BaseModel):
    metric_name: str
    horizon_days: int
    model: ForecastModel
    evidence: Evidence
    reason: str


class BacktestSummary(BaseModel):
    id: UUID
    cluster_id: str
    display_name: str
    dataset: DatasetRef
    data_start: datetime
    data_end: datetime
    events: list[str]
    created_at: datetime


class BacktestDetail(BacktestSummary):
    # Metric to the share of its hours that were measured.
    coverage: dict[str, float]
    # One per metric and horizon, also for horizons that could not be tested.
    selections: list[ModelSelection]


class BacktestTest(BaseModel):
    """One forecast from the past. The last day is the mean of the last 24 hours of the horizon."""

    origin: datetime
    mae: float
    bias: float
    last_day: datetime
    predicted: float
    actual: float | None


class ModelScore(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model: ForecastModel
    # Null: all history before each test.
    training_days: int | None
    windows: int
    # Tests that fit next to each other without sharing measurements.
    independent: int
    evidence: Evidence
    observations: int
    mae: float
    rmse: float
    # Null when they would divide by zero.
    mape: float | None
    wape: float | None
    mase: float | None
    # Positive: too high.
    bias: float
    # Percent of the measurements inside the interval. Null when a test had none.
    coverage_80: float | None
    coverage_95: float | None
    autocorrelation: float | None
    # Hourly errors at 5, 25, 50, 75 and 95 percent.
    quantiles: Annotated[list[float], Field(min_length=5, max_length=5)]
    tests: list[BacktestTest]


class BacktestScores(BaseModel):
    """One metric and horizon. Errors are in the unit of the metric, forecast minus measurement."""

    metric_name: str
    unit: str
    horizon_days: int
    # All at the same origins.
    models: list[ModelScore]
    # All at the same, later origins. Baselines are absent: they use no more than a week.
    training_windows: list[ModelScore]
