"""EgressIP pools, their snapshots and when they run out (ADR 015)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.growth import CrossingRead, PlanningRead

Entry = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Entries = Annotated[list[Entry], Field(max_length=500)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=45)]


class PoolAddresses(BaseModel):
    """Networks, included ranges and what is taken off. Entries: CIDR, start-end or one address."""

    model_config = ConfigDict(extra="forbid")

    cidrs: Entries = []
    ranges: Annotated[list[Entry], Field(min_length=1, max_length=500)]
    excluded: Entries = []
    reserved: Entries = []
    other_systems: Entries = []
    # From when this definition holds. Default: now. A later moment plans an extension.
    valid_from: datetime | None = None


class PoolWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    network_zone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=63)] | None = (
        None
    )
    description: Annotated[str, StringConstraints(max_length=2000)] | None = None
    enabled: bool = True
    clusters: Annotated[list[str], Field(min_length=1, max_length=20)]
    planning_pct: Annotated[int, Field(ge=1, le=100)] = 80
    reserve_pct: Annotated[int, Field(ge=0, le=99)] = 0
    lead_days: Annotated[int, Field(ge=0, le=730)] = 30
    alarm_pcts: Annotated[list[Annotated[int, Field(ge=1, le=100)]], Field(max_length=10)] = [
        70,
        80,
        90,
        100,
    ]
    manual_rate_per_day: float | None = None
    addresses: PoolAddresses


class VersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    valid_from: datetime
    family: int
    cidrs: list[str]
    ranges: list[str]
    excluded: list[str]
    reserved: list[str]
    other_systems: list[str]
    created_by: str | None
    # |U|, as text: an IPv6 pool can hold more than a number of JavaScript keeps exactly.
    capacity: str


class PoolRead(BaseModel):
    id: int
    name: str
    network_zone: str | None
    description: str | None
    enabled: bool
    clusters: list[str]
    synthetic: bool
    planning_pct: int
    reserve_pct: int
    lead_days: int
    alarm_pcts: list[int]
    manual_rate_per_day: float | None
    versions: list[VersionRead]
    snapshots: int
    updated_at: datetime


class SnapshotWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    taken_at: datetime
    complete: bool = True
    requested: Annotated[list[Address], Field(max_length=10_000)] = []
    # Address to node, from status.items of the EgressIP objects.
    assigned: Annotated[dict[Address, str], Field(max_length=10_000)] = {}
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None


class SnapshotCsv(BaseModel):
    """Lines of cluster_id,taken_at,address,state[,node]; state requested or assigned."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(max_length=2_000_000)]
    complete: bool = True


class SnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cluster_id: str
    taken_at: datetime
    source: str
    complete: bool
    requested: int
    assigned: int
    note: str | None
    created_by: str | None


class OccupancyRead(BaseModel):
    capacity: str
    occupied: int
    free: str
    requested: int
    assigned: int
    requested_not_assigned: int
    status_only: int
    outside: list[str]


class FlowRead(BaseModel):
    given: int
    returned: int
    days: float
    pairs: int
    net_per_day: float | None


class RateCase(BaseModel):
    """One way to estimate the net rate; the two ways are compared, never added."""

    name: Literal["direct", "groups"]
    net_per_day: float | None
    source: Literal["snapshots", "manual", "groups", "none"]
    crossings: list[CrossingRead]
    planning: PlanningRead


class PoolForecast(BaseModel):
    pool: PoolRead
    origin: datetime | None
    # Days since the newest complete snapshot of every cluster of the pool.
    age_days: float | None
    occupancy: OccupancyRead | None
    flow: FlowRead
    capacity_changes: list[tuple[int, str]]
    cases: list[RateCase]
    clusters_without_snapshot: list[str]
