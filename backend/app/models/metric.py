"""Time series storage: one row per series, and one narrow table of points per level."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    false,
)
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.models.base import Base, one_of
from app.models.enums import MetricLevel


class MetricSeries(Base):
    """A metric with its labels, for one cluster in one dataset."""

    __tablename__ = "metric_series"
    __table_args__ = (
        CheckConstraint(one_of("level", MetricLevel), name="level"),
        Index(
            "uq_metric_series_identity",
            "dataset_id",
            "cluster_id",
            "metric_name",
            "node",
            "node_role",
            "namespace",
            "workload_kind",
            "workload_name",
            "container",
            unique=True,
        ),
        Index("ix_metric_series_cluster_id", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    level: Mapped[str] = mapped_column(String(16))
    metric_name: Mapped[str] = mapped_column(String(64))
    # Labels that do not apply are empty strings, so the unique index covers them.
    node: Mapped[str] = mapped_column(String(253), server_default="")
    # Part of the identity: a node that changes its role starts a new series (ADR 014).
    node_role: Mapped[str] = mapped_column(String(16), server_default="")
    namespace: Mapped[str] = mapped_column(String(63), server_default="")
    workload_kind: Mapped[str] = mapped_column(String(63), server_default="")
    workload_name: Mapped[str] = mapped_column(String(253), server_default="")
    container: Mapped[str] = mapped_column(String(63), server_default="")


class PointMixin:
    """Columns are ordered by size to avoid padding: these tables hold millions of rows."""

    @declared_attr.directive
    def __table_args__(cls) -> tuple[PrimaryKeyConstraint]:
        # Series first: every query reads a time range of known series.
        return (PrimaryKeyConstraint("series_id", "timestamp"),)

    timestamp: Mapped[datetime] = mapped_column(sort_order=1)
    value: Mapped[float] = mapped_column(sort_order=2)
    series_id: Mapped[int] = mapped_column(
        ForeignKey("metric_series.id", ondelete="CASCADE"), sort_order=3
    )
    # Import batch that delivered the point. No foreign key, to keep bulk inserts fast.
    batch_id: Mapped[int] = mapped_column(sort_order=4)
    suspect: Mapped[bool] = mapped_column(server_default=false(), sort_order=5)


class ClusterMetric(PointMixin, Base):
    __tablename__ = "cluster_metrics"


class NodeMetric(PointMixin, Base):
    __tablename__ = "node_metrics"


class WorkloadMetric(PointMixin, Base):
    __tablename__ = "workload_metrics"


POINT_TABLES: dict[MetricLevel, type[ClusterMetric | NodeMetric | WorkloadMetric]] = {
    MetricLevel.CLUSTER: ClusterMetric,
    MetricLevel.NODE: NodeMetric,
    MetricLevel.WORKLOAD: WorkloadMetric,
}
