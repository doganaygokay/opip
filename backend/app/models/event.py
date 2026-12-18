"""Business events: decisions that change demand or capacity."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, one_of
from app.models.cluster import Cluster


class EventKind(StrEnum):
    PULSE = "pulse"  # temporary
    STEP = "step"  # permanent
    RAMP = "ramp"  # change of growth
    SEASONAL = "seasonal"  # recurring
    CAPACITY = "capacity"  # worker nodes added or removed


class BusinessEvent(TimestampMixin, Base):
    __tablename__ = "business_events"
    __table_args__ = (
        CheckConstraint(one_of("kind", EventKind), name="kind"),
        CheckConstraint("ends_at > starts_at", name="period"),
        CheckConstraint("(kind = 'seasonal') = (repeat_days IS NOT NULL)", name="repeat_days"),
        Index("ix_business_events_cluster_id_dataset_id", "cluster_id", "dataset_id"),
        Index("ix_business_events_dataset_id", "dataset_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    # An event explains one dataset. Events of synthetic data never reach real data.
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
    repeat_days: Mapped[int | None]
    # Metric to its expected change in the unit of the metric, per day for a ramp.
    impacts: Mapped[dict[str, float]] = mapped_column(JSONB)
    # Only a what-if question: part of a forecast when chosen, never by default.
    hypothetical: Mapped[bool] = mapped_column(server_default=false())

    cluster: Mapped[Cluster] = relationship()
