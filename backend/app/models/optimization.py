"""Stored recommendations: one run per cluster and dataset, one row per container."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.analytics.rightsizing.engine import Decision, Reason, Risk
from app.models.base import Base, one_of
from app.models.cluster import Cluster
from app.models.dataset import Dataset


class OptimizationRun(Base):
    __tablename__ = "optimization_runs"
    __table_args__ = (
        # A new analysis replaces the previous one.
        Index("uq_optimization_runs_cluster", "cluster_id", "dataset_id", unique=True),
        Index("ix_optimization_runs_dataset_id", "dataset_id"),
        Index("ix_optimization_runs_job_id", "job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    cpu_margin_pct: Mapped[int]
    memory_margin_pct: Mapped[int]
    min_coverage_pct: Mapped[int]
    # Namespace patterns whose CPU is judged by a higher percentile.
    critical: Mapped[list[str]] = mapped_column(JSONB)
    # Average requests of the whole cluster, for comparison. Null if not measured.
    cluster_cpu_request: Mapped[float | None]
    cluster_memory_request: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    cluster: Mapped[Cluster] = relationship()
    dataset: Mapped[Dataset] = relationship()


def _nullable(column: str, values: type) -> str:
    return f"{column} IS NULL OR {one_of(column, values)}"


class Recommendation(Base):
    """Values are per replica, except the gains, which are for all replicas."""

    __tablename__ = "resource_recommendations"
    __table_args__ = (
        CheckConstraint(one_of("cpu_decision", Decision), name="cpu_decision"),
        CheckConstraint(one_of("memory_decision", Decision), name="memory_decision"),
        CheckConstraint(one_of("cpu_reason", Reason), name="cpu_reason"),
        CheckConstraint(one_of("memory_reason", Reason), name="memory_reason"),
        CheckConstraint(_nullable("cpu_risk", Risk), name="cpu_risk"),
        CheckConstraint(_nullable("memory_risk", Risk), name="memory_risk"),
        Index("ix_resource_recommendations_run_id_namespace", "run_id", "namespace"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("optimization_runs.id", ondelete="CASCADE"))
    namespace: Mapped[str] = mapped_column(String(63))
    workload_kind: Mapped[str] = mapped_column(String(63))
    workload_name: Mapped[str] = mapped_column(String(253))
    container: Mapped[str] = mapped_column(String(63))
    # Average over the period.
    replicas: Mapped[float]
    autoscaled: Mapped[bool]
    critical: Mapped[bool]
    days: Mapped[float]
    coverage_pct: Mapped[float]
    restarts: Mapped[int]
    oom_kills: Mapped[int]
    throttled_mean: Mapped[float | None]
    throttled_p95: Mapped[float | None]

    cpu_request: Mapped[float | None]
    cpu_limit: Mapped[float | None]
    cpu_decision: Mapped[str] = mapped_column(String(16))
    cpu_reason: Mapped[str] = mapped_column(String(32))
    cpu_recommended: Mapped[float | None]
    cpu_recommended_limit: Mapped[float | None]
    cpu_risk: Mapped[str | None] = mapped_column(String(16))
    cpu_flags: Mapped[list[str]] = mapped_column(JSONB)
    cpu_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    cpu_gain: Mapped[float]

    memory_request: Mapped[float | None]
    memory_limit: Mapped[float | None]
    memory_decision: Mapped[str] = mapped_column(String(16))
    memory_reason: Mapped[str] = mapped_column(String(32))
    memory_recommended: Mapped[float | None]
    memory_recommended_limit: Mapped[float | None]
    memory_risk: Mapped[str | None] = mapped_column(String(16))
    memory_flags: Mapped[list[str]] = mapped_column(JSONB)
    memory_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    memory_gain: Mapped[float]

    run: Mapped[OptimizationRun] = relationship()
