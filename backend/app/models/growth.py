"""Application groups and EgressIP pools (ADR 015). Configuration and manual entries only: nothing
here is ever sent to a cluster."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, one_of
from app.models.cluster import Cluster


class AppGroupMapping(TimestampMixin, Base):
    """A namespace put into a group by hand; wins over the suffix rule."""

    __tablename__ = "app_group_mappings"
    __table_args__ = (UniqueConstraint("cluster_id", "namespace"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    namespace: Mapped[str] = mapped_column(String(63))
    group_name: Mapped[str] = mapped_column(String(63))
    environment: Mapped[str] = mapped_column(String(16))
    changed_by: Mapped[str | None] = mapped_column(String(100))


class IpPoolCluster(Base):
    """Clusters that draw from a pool. More than one: a shared pool, counted as a union."""

    __tablename__ = "ip_pool_clusters"

    pool_id: Mapped[int] = mapped_column(
        ForeignKey("ip_pools.id", ondelete="CASCADE"), primary_key=True
    )
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("clusters.id", ondelete="CASCADE"), primary_key=True
    )
    cluster: Mapped[Cluster] = relationship()


class IpPool(TimestampMixin, Base):
    __tablename__ = "ip_pools"
    __table_args__ = (
        CheckConstraint("planning_pct BETWEEN 1 AND 100", name="planning_pct"),
        CheckConstraint("reserve_pct BETWEEN 0 AND 99", name="reserve_pct"),
        CheckConstraint("lead_days >= 0", name="lead_days"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    network_zone: Mapped[str | None] = mapped_column(String(63))
    description: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(server_default=true())
    planning_pct: Mapped[int] = mapped_column(server_default="80")
    reserve_pct: Mapped[int] = mapped_column(server_default="0")
    # Days from asking for a new block until it can be used.
    lead_days: Mapped[int] = mapped_column(server_default="30")
    alarm_pcts: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default="{70,80,90,100}")
    # Entered by hand when no two complete snapshots give a rate. Addresses per day, net.
    manual_rate_per_day: Mapped[float | None]

    clusters: Mapped[list[IpPoolCluster]] = relationship(cascade="all, delete-orphan")
    versions: Mapped[list["IpPoolVersion"]] = relationship(
        cascade="all, delete-orphan", order_by="IpPoolVersion.valid_from"
    )


class IpPoolVersion(Base):
    """The addresses of a pool from a moment on. A change is a new version, so a change of capacity
    is never read as addresses given or returned."""

    __tablename__ = "ip_pool_versions"
    __table_args__ = (UniqueConstraint("pool_id", "valid_from"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("ip_pools.id", ondelete="CASCADE"))
    valid_from: Mapped[datetime]
    family: Mapped[int]
    cidrs: Mapped[list[str]] = mapped_column(ARRAY(String(64)), server_default="{}")
    ranges: Mapped[list[str]] = mapped_column(ARRAY(String(100)))
    excluded: Mapped[list[str]] = mapped_column(ARRAY(String(100)), server_default="{}")
    reserved: Mapped[list[str]] = mapped_column(ARRAY(String(100)), server_default="{}")
    other_systems: Mapped[list[str]] = mapped_column(ARRAY(String(100)), server_default="{}")
    created_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SnapshotSource(StrEnum):
    MANUAL = "manual"
    CSV = "csv"
    COLLECTOR = "collector"  # planned: the inventory of slice 2


class IpSnapshot(Base):
    """EgressIP addresses of one cluster at one moment. The same moment again replaces it."""

    __tablename__ = "ip_snapshots"
    __table_args__ = (
        CheckConstraint(one_of("source", SnapshotSource), name="source"),
        UniqueConstraint("pool_id", "cluster_id", "taken_at"),
        Index("ix_ip_snapshots_cluster_id", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("ip_pools.id", ondelete="CASCADE"))
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    taken_at: Mapped[datetime]
    source: Mapped[str] = mapped_column(String(16))
    # False for a partial list: never read as addresses returned.
    complete: Mapped[bool] = mapped_column(server_default=true())
    # spec.egressIPs of the objects, and status.items as address to node.
    requested: Mapped[list[str]] = mapped_column(ARRAY(String(45)), server_default="{}")
    assigned: Mapped[dict[str, str]] = mapped_column(JSONB, server_default="{}")
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    cluster: Mapped[Cluster] = relationship()


class NamespaceHour(Base):
    """Concurrent total of a namespace for one hour, kept so that groups need no raw points.

    At each moment the total is the sum of value x running replicas over the workloads of the
    namespace (DATA_CONTRACT.md); a moment where a value lacks its replica count is left out, never
    counted as zero. `total` adds up the totals of the moments kept, `moments` counts them, so that
    the average of any longer bucket is sum(total) / sum(moments). Written by the import of each
    batch for its hours (app/ingestion/namespace_hours.py).
    """

    __tablename__ = "namespace_hours"
    __table_args__ = (
        PrimaryKeyConstraint("dataset_id", "cluster_id", "metric_name", "namespace", "hour"),
        Index("ix_namespace_hours_cluster_id", "cluster_id"),
    )

    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    metric_name: Mapped[str] = mapped_column(String(64))
    namespace: Mapped[str] = mapped_column(String(63))
    hour: Mapped[datetime]
    total: Mapped[float] = mapped_column(Float)
    moments: Mapped[int] = mapped_column(Integer)
    # First and last moment kept in the hour: when a namespace was first and last seen.
    first_at: Mapped[datetime]
    last_at: Mapped[datetime]


class NamespaceLifecycle(Base):
    """One life of a namespace: its name and creation time, and when the inventory saw it.

    From the metric namespace_created (Unix time of metadata.creationTimestamp). A name created
    again gets a new creation time and so a new row; kube-state-metrics gives no UID. A life whose
    `last_seen` is older than the newest inventory moment has ended between `last_seen` and the next
    moment. Written by the import of each batch (app/ingestion/namespace_hours.py).
    """

    __tablename__ = "namespace_lifecycles"
    __table_args__ = (
        PrimaryKeyConstraint("dataset_id", "cluster_id", "namespace", "created_at"),
        Index("ix_namespace_lifecycles_cluster_id", "cluster_id"),
    )

    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    namespace: Mapped[str] = mapped_column(String(63))
    created_at: Mapped[datetime]
    first_seen: Mapped[datetime]
    last_seen: Mapped[datetime]
