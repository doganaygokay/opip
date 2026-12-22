"""Application groups and EgressIP pools (ADR 015). Configuration and manual entries only: nothing
here is ever sent to a cluster."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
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
