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


class GroupRead(BaseModel):
    name: str
    environments: list[EnvironmentRead]
    first_observed: datetime | None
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
