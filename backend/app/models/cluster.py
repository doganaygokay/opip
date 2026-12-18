from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Identity, String, Text, false, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, one_of
from app.models.dataset import Dataset


class ClusterEnvironment(StrEnum):
    PROD = "PROD"
    NONPROD = "NONPROD"
    DEV = "DEV"
    TEST = "TEST"
    UAT = "UAT"


class SourceType(StrEnum):
    SYNTHETIC = "synthetic"
    LOCAL_FOLDER = "local_folder"
    SHARED_FOLDER = "shared_folder"

    @property
    def is_synthetic(self) -> bool:
        return self is SourceType.SYNTHETIC


class ClusterGroup(TimestampMixin, Base):
    """Logical group of clusters, e.g. an active-active pair."""

    __tablename__ = "cluster_groups"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(63), unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class Cluster(TimestampMixin, Base):
    """An analysed cluster, its data source and its thresholds."""

    __tablename__ = "clusters"
    __table_args__ = (
        CheckConstraint("cluster_id ~ '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'", name="cluster_id_format"),
        CheckConstraint(one_of("environment", ClusterEnvironment), name="environment"),
        CheckConstraint(one_of("source_type", SourceType), name="source_type"),
        CheckConstraint(
            "source_type = 'synthetic' OR folder_path IS NOT NULL", name="folder_path_required"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # Stable external identifier used in files and folder names, e.g. "nonprod-01".
    cluster_id: Mapped[str] = mapped_column(String(63), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(String(16))
    network_zone: Mapped[str | None] = mapped_column(String(63))
    openshift_version: Mapped[str | None] = mapped_column(String(32))
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("cluster_groups.id", ondelete="SET NULL"), index=True
    )
    enabled: Mapped[bool] = mapped_column(server_default=true())
    timezone: Mapped[str] = mapped_column(String(64), server_default="UTC")

    source_type: Mapped[str] = mapped_column(String(16), server_default="synthetic")
    # Path inside the container, below the import root. Null for synthetic clusters.
    folder_path: Mapped[str | None] = mapped_column(Text)
    auto_import: Mapped[bool] = mapped_column(server_default=false())
    import_interval_minutes: Mapped[int] = mapped_column(server_default="15")
    last_import_success_at: Mapped[datetime | None]
    last_import_failure_at: Mapped[datetime | None]

    cpu_warning_pct: Mapped[int] = mapped_column(server_default="80")
    memory_warning_pct: Mapped[int] = mapped_column(server_default="80")
    pod_warning_pct: Mapped[int] = mapped_column(server_default="80")
    headroom_pct: Mapped[int] = mapped_column(server_default="20")
    min_coverage_pct: Mapped[int] = mapped_column(server_default="90")
    hardware: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    # The dataset shown by default. Every query is limited to one dataset.
    active_dataset_id: Mapped[int | None] = mapped_column(
        # use_alter: datasets refer to clusters as well, so this key is added afterwards.
        ForeignKey("datasets.id", ondelete="SET NULL", use_alter=True),
        index=True,
    )

    group: Mapped[ClusterGroup | None] = relationship()
    active_dataset: Mapped[Dataset | None] = relationship(foreign_keys=active_dataset_id)
