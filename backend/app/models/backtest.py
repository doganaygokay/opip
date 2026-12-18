"""Stored backtests: how well each model predicted data it had not seen."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.analytics.forecasting.models import ForecastModel
from app.models.base import Base, one_of
from app.models.cluster import Cluster
from app.models.dataset import Dataset


class BacktestRun(Base):
    __tablename__ = "backtests"
    __table_args__ = (
        Index("ix_backtests_cluster_id_created_at", "cluster_id", "created_at"),
        Index("ix_backtests_dataset_id", "dataset_id"),
        Index("ix_backtests_job_id", "job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    data_start: Mapped[datetime]
    data_end: Mapped[datetime]
    # Names of the events that were taken into account.
    events: Mapped[list[str]] = mapped_column(JSONB)
    # Metric to the share of its hours that were measured.
    coverage: Mapped[dict[str, float]] = mapped_column(JSONB)
    # Chosen model, evidence and reason for every metric and horizon.
    selections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    cluster: Mapped[Cluster] = relationship()
    dataset: Mapped[Dataset] = relationship()


class BacktestResult(Base):
    """Scores of one model for one metric and horizon."""

    __tablename__ = "backtest_results"
    __table_args__ = (
        CheckConstraint(one_of("model", ForecastModel), name="model"),
        Index("ix_backtest_results_lookup", "backtest_id", "metric_name", "horizon_days"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    backtest_id: Mapped[UUID] = mapped_column(ForeignKey("backtests.id", ondelete="CASCADE"))
    metric_name: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(32))
    horizon_days: Mapped[int]
    # Null: all history before each test. Otherwise part of the comparison of training windows.
    training_days: Mapped[int | None]
    windows: Mapped[int]
    independent: Mapped[int]
    observations: Mapped[int]
    mae: Mapped[float]
    rmse: Mapped[float]
    mape: Mapped[float | None]
    wape: Mapped[float | None]
    mase: Mapped[float | None]
    bias: Mapped[float]
    coverage_80: Mapped[float | None]
    coverage_95: Mapped[float | None]
    autocorrelation: Mapped[float | None]
    # Hourly errors at 5, 25, 50, 75 and 95 percent.
    quantiles: Mapped[list[float]] = mapped_column(JSONB)
    # One entry per test: origin, its error, and the last day as predicted and as measured.
    tests: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
