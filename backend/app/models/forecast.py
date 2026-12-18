"""Stored forecasts: a run, its metrics, and their hourly points."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.analytics.forecasting.models import ForecastModel
from app.models.base import Base, one_of
from app.models.cluster import Cluster
from app.models.dataset import Dataset

# Choose the model of every metric with a backtest.
AUTOMATIC = "auto"


class ForecastRun(Base):
    """Forecasts of every metric of a cluster, made together."""

    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint(f"model = '{AUTOMATIC}' OR {one_of('model', ForecastModel)}", name="model"),
        Index("ix_forecasts_cluster_id_created_at", "cluster_id", "created_at"),
        Index("ix_forecasts_dataset_id", "dataset_id"),
        Index("ix_forecasts_job_id", "job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    # A forecast belongs to the data it was calculated from, also when another dataset is shown.
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    # As requested; the model of a metric is stored with its series.
    model: Mapped[str] = mapped_column(String(32))
    horizon_days: Mapped[int]
    headroom_pct: Mapped[int]
    training_start: Mapped[datetime]
    # End of the training data and start of the forecast.
    origin: Mapped[datetime]
    # The events that were considered, as they were at that time.
    events: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    # Worker nodes needed, by resource. Null when a resource could not be forecast.
    nodes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    cluster: Mapped[Cluster] = relationship()
    dataset: Mapped[Dataset] = relationship()
    series: Mapped[list["ForecastSeries"]] = relationship(
        order_by="ForecastSeries.id", cascade="all, delete-orphan", passive_deletes=True
    )


class ForecastSeries(Base):
    __tablename__ = "forecast_series"
    __table_args__ = (
        CheckConstraint(one_of("model", ForecastModel), name="model"),
        Index("uq_forecast_series_metric", "forecast_id", "metric_name", unique=True),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    forecast_id: Mapped[UUID] = mapped_column(ForeignKey("forecasts.id", ondelete="CASCADE"))
    metric_name: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(32))
    # Evidence and reason of an automatic choice.
    selection: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    # The newest hourly averages. Null when capacity was not measured.
    current: Mapped[float]
    capacity: Mapped[float | None]
    # Level at the origin, growth per day, deviations by hour of the week, and effects of events:
    # the whole model. The level leaves the events out.
    level: Mapped[float]
    slope: Mapped[float]
    # At the origin: the slope and changes of growth by past events.
    growth_per_day: Mapped[float]
    growth_low: Mapped[float | None]
    growth_high: Mapped[float | None]
    pattern: Mapped[list[float]] = mapped_column(JSONB)
    effects: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    # Planned changes of the capacity, in the same form.
    capacity_effects: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'")
    )
    # The same model without any event. Null when no event had an effect.
    without_events: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    coverage_pct: Mapped[float]
    # Days from the origin that have a prediction interval.
    interval_days: Mapped[int]
    crossings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)


class ForecastPoint(Base):
    """Forecast of one hour, which starts at the timestamp."""

    __tablename__ = "forecast_points"
    __table_args__ = (PrimaryKeyConstraint("series_id", "timestamp"),)

    series_id: Mapped[int] = mapped_column(ForeignKey("forecast_series.id", ondelete="CASCADE"))
    timestamp: Mapped[datetime]
    value: Mapped[float]
    without_events: Mapped[float | None]
    lower_80: Mapped[float | None]
    upper_80: Mapped[float | None]
    lower_95: Mapped[float | None]
    upper_95: Mapped[float | None]
