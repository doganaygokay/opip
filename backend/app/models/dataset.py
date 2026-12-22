from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, one_of


class DatasetKind(StrEnum):
    SYNTHETIC = "synthetic"
    REAL = "real"


class Dataset(Base):
    """Origin of measurements. One per generator run, and one per cluster for real data."""

    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(one_of("kind", DatasetKind), name="kind"),
        CheckConstraint(
            "(kind = 'real') = (cluster_id IS NOT NULL)", name="real_belongs_to_cluster"
        ),
        Index(
            "uq_datasets_real_cluster_id",
            "cluster_id",
            unique=True,
            postgresql_where=text("kind = 'real'"),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # Public identifier, used in manifests and folder names.
    uid: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    # Generator input; enough to reproduce the files. Null for real data.
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Hours before this time still lack their namespace totals (NamespaceHour): set for data stored
    # before those totals existed, moved back day by day by the data worker, null when done.
    namespace_hours_pending_before: Mapped[datetime | None]
