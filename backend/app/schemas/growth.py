"""Application groups, their consumption and growth scenarios (ADR 015)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.cluster import DatasetRef

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"),
]
Environment = Literal["dev", "test", "uat", "preprod"]

GroupMetric = Literal[
    "cpu_request",
    "cpu_usage",
    "cpu_limit",
    "memory_request",
    "memory_working_set",
    "memory_limit",
    "pods",
]
Resource = Literal["cpu_request", "memory_request", "pods", "cpu_usage", "memory_working_set"]


class Statistics(BaseModel):
    mean: float | None
    median: float | None
    p90: float | None
    p95: float | None
    maximum: float | None
    samples: int
    coverage: float


class TypicalGroup(BaseModel):
    """Across groups, each weighing the same."""

    mean: float | None
    median: float | None
    groups: int
    measured_empty: int
    without_data: int


class EnvironmentRead(BaseModel):
    environment: str
    namespace: str
    source: Literal["manual", "app_id", "suffix"]
    # First and last running pod in the stored metrics: observations, not creation.
    first_observed: datetime | None
    last_observed: datetime | None
    # metadata.creationTimestamp from the namespace inventory; None before contract 1.2 data.
    created: datetime | None = None


class GroupRead(BaseModel):
    name: str
    environments: list[EnvironmentRead]
    first_observed: datetime | None
    # The earliest creation time of its environments.
    created: datetime | None = None
    consumption: dict[GroupMetric, Statistics]


class ConflictRead(BaseModel):
    group: str
    environment: str
    namespaces: list[str]


class Opening(BaseModel):
    """A group or an environment first seen in the metrics after collection began."""

    group: str
    environment: str
    kind: Literal["opened", "expanded"]
    at: datetime


class BusinessCount(BaseModel):
    """Applications of an active-active group of clusters, counted once each."""

    clusters: list[str]
    groups: int


class GroupView(BaseModel):
    cluster_id: str
    display_name: str
    dataset: DatasetRef | None
    # True when the role sees some namespaces only: totals cover what it sees.
    partial: bool
    period_start: datetime | None
    period_end: datetime | None
    bucket_seconds: int
    environment: Environment | None
    groups: list[GroupRead]
    typical: dict[GroupMetric, TypicalGroup]
    environments_per_group: float | None
    unmatched: list[str]
    system: list[str]
    conflicts: list[ConflictRead]
    # Openings are counted from one day after the first stored measurement: what existed before is
    # not new.
    observed_since: datetime | None
    openings_counted_from: datetime | None
    openings: list[Opening]
    business: BusinessCount | None
    # Hours before this time are still being summarised after an upgrade: the period starts there at
    # the earliest, and namespaces may have been seen earlier than shown. None when all are ready.
    pending_before: datetime | None


class MappingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    namespace: str
    group_name: str
    environment: str
    changed_by: str | None
    updated_at: datetime


class MappingWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    namespace: Name
    group_name: Name
    environment: Environment


PerGroup = dict[Resource, Annotated[float, Field(ge=0)] | None]


class ScenarioCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Literal["low", "base", "high"]
    new_groups_per_month: Annotated[float, Field(ge=0, le=10_000)]
    closed_groups_per_month: Annotated[float, Field(ge=0, le=10_000)] = 0
    # Environments added to groups that exist already.
    new_environments_per_month: Annotated[float, Field(ge=0, le=10_000)] = 0


class PlannedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: Annotated[int, Field(ge=0, le=730)]
    resource: Resource
    # Net change of demand from that day on, in the unit of the resource.
    change: float


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon_days: Annotated[int, Field(ge=7, le=730)] = 365
    lead_days: Annotated[int, Field(ge=0, le=730)] = 30
    threshold_pct: Annotated[int, Field(ge=1, le=100)] = 80
    reserve_pct: Annotated[int, Field(ge=0, le=99)] = 0
    # What one whole group needs, all environments together. Null: not known.
    per_group: PerGroup
    environments_per_group: Annotated[float, Field(gt=0, le=20)] | None = None
    cases: Annotated[list[ScenarioCase], Field(min_length=1, max_length=3)]
    changes: Annotated[list[PlannedChange], Field(max_length=50)] = []


CrossingStatus = Literal[
    "exceeded", "reached", "beyond_horizon", "not_growing", "no_capacity", "no_data"
]


class CrossingRead(BaseModel):
    pct: float
    status: CrossingStatus
    day: int | None
    at: datetime | None


class PlanningRead(BaseModel):
    """When the planning limit is reached and when to ask for capacity at the latest."""

    limit: float
    status: CrossingStatus
    day: int | None
    at: datetime | None
    request_by_day: int | None
    request_by: datetime | None
    overdue: bool


class HorizonRead(BaseModel):
    days: int
    demand: float
    share: float | None


class CaseResult(BaseModel):
    name: Literal["low", "base", "high"]
    change_per_day: float
    path: list[float]
    crossings: list[CrossingRead]
    planning: PlanningRead
    horizons: list[HorizonRead]


class ResourceResult(BaseModel):
    resource: Resource
    unit: str
    # Usage is followed apart from the requests: it never decides how many groups fit.
    kind: Literal["request", "usage"]
    present: float | None
    capacity: float | None
    per_group: float | None
    cases: list[CaseResult]


class FitRead(BaseModel):
    by_resource: dict[str, int | None]
    groups: int | None
    limited_by: str | None
    conditional: bool


class ScenarioResult(BaseModel):
    cluster_id: str
    dataset: DatasetRef | None
    # The newest measurement: day 0. Never moved to today.
    origin: datetime | None
    stale: bool | None
    horizon_days: int
    lead_days: int
    threshold_pct: int
    reserve_pct: int
    days_per_month: float
    resources: list[ResourceResult]
    first_bottleneck: dict[str, str | None]
    fit: FitRead


# --- Namespace capacity (ADR 016) --------------------------------------------------------------

RoomResource = Literal["cpu_request", "memory_request", "pods"]


class NamespaceRead(BaseModel):
    namespace: str
    group: str | None
    environment: Environment | None
    created: datetime
    # From the newest inventory moment.
    age_days: float
    first_seen: datetime
    last_seen: datetime
    closed: bool
    # Mean of the concurrent total in the period; None without measurements.
    consumption: dict[RoomResource, float | None]


class RateRead(BaseModel):
    window_days: int
    covered_days: float
    events: int
    per_day: float | None
    per_month: float | None
    # False: the source starts inside the window.
    complete: bool


class PerNamespace(BaseModel):
    """Across the namespaces that exist, each weighing the same."""

    mean: float | None
    median: float | None
    namespaces: int  # with measurements
    without_data: int


class RoomRead(BaseModel):
    resource: RoomResource
    unit: str
    present: float | None
    capacity: float | None
    limit: float | None
    per_namespace: float | None
    fits: int | None
    planning: CrossingRead
    full: CrossingRead


class NamespaceFit(BaseModel):
    by_resource: dict[str, int | None]
    namespaces: int | None
    limited_by: str | None
    # A resource without measurements may be tighter.
    conditional: bool


class NamespaceView(BaseModel):
    cluster_id: str
    dataset: DatasetRef | None
    partial: bool
    # inventory: creation times are collected; none: no data of contract 1.2 yet.
    source: Literal["inventory", "none"]
    inventory_since: datetime | None
    inventory_newest: datetime | None
    # The newest cluster measurement: day 0 of the projection. Never moved to today.
    origin: datetime | None
    stale: bool | None
    period_start: datetime | None
    period_end: datetime | None
    window_days: int
    threshold_pct: int
    reserve_pct: int
    days_per_month: float
    namespaces: list[NamespaceRead]
    existing: int
    openings: list[RateRead]
    closings: list[RateRead]
    group_openings: list[RateRead]
    # Openings minus closings of the chosen window, per day. Closings count as zero while the
    # inventory has not covered the window: closings_assumed says so.
    opened_per_day: float | None
    closed_per_day: float
    closings_assumed: bool
    per_namespace: dict[RoomResource, PerNamespace]
    rooms: list[RoomRead]
    fit: NamespaceFit


# --- Remaining group capacity (ADR 017) ---------------------------------------------------------

Kind = Literal["request", "usage", "limit"]
CapacityResource = Literal["cpu", "memory", "pods"]


class ProfileRead(BaseModel):
    """Reference value of one kind and resource: the mean of the mature groups' means."""

    kind: Kind
    resource: CapacityResource
    mean: float | None
    groups: int = Field(description="Mature groups with a value")
    samples: int = Field(description="Hours of those groups in the period")
    coverage: float | None = Field(description="samples / (groups x hours of the period used)")


class CapacityResourceRead(BaseModel):
    resource: CapacityResource
    unit: Literal["cores", "bytes", "count"]
    allocatable: float | None
    budget: float | None
    load: float | None
    average: float | None
    extra: float | None
    remaining: float | None = Field(description="Negative when the budget is exceeded")
    fits: int | None
    problem: str | None


class CapacityScenarioRead(BaseModel):
    kind: Kind
    groups: int | None
    namespaces: int | None
    limited_by: list[CapacityResource]
    resources: list[CapacityResourceRead]
    problems: list[str]


class YoungGroupRead(BaseModel):
    name: str
    opened: datetime
    age_days: float
    namespaces: int


class RemainingView(BaseModel):
    """How many more application groups fit, per kind. A planning estimate from cluster totals; it
    says nothing about where pods would be placed."""

    cluster_id: str
    dataset: DatasetRef | None
    partial: bool = Field(description="A role limited to namespaces gets no numbers")
    calculated_at: datetime
    data_hour: datetime | None = Field(description="Hour of the current values and the load")
    maturity_days: int
    window_days: int
    safety_pct: float
    period_start: datetime | None
    period_end: datetime | None
    used_days: float | None = Field(description="Days of the period with data, if fewer")
    mature: int
    young: int
    unknown: int
    namespaces_per_group: float | None
    young_groups: list[YoungGroupRead]
    unknown_groups: list[str]
    without_limits: int = Field(description="Groups with a container without a CPU or memory limit")
    profile: list[ProfileRead]
    scenarios: list[CapacityScenarioRead]
    problems: list[str]
