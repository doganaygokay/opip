from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.analytics.rightsizing.engine import Decision, Flag, Reason, Risk
from app.schemas.cluster import DatasetRef

NamespacePattern = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9*?-]{1,63}$")
]


class OptimizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    # Counted back from the newest measurement.
    days: Annotated[int, Field(ge=7, le=365)] = 28
    # Added to the measured need.
    cpu_margin_pct: Annotated[int, Field(ge=0, le=300)] = 20
    memory_margin_pct: Annotated[int, Field(ge=0, le=300)] = 20
    critical_namespaces: Annotated[list[NamespacePattern], Field(max_length=100)] = []


class RunRead(BaseModel):
    id: UUID
    cluster_id: str
    display_name: str
    environment: str
    dataset: DatasetRef
    period_start: datetime
    period_end: datetime
    cpu_margin_pct: int
    memory_margin_pct: int
    min_coverage_pct: int
    critical: list[str]
    created_at: datetime


class UsageStatistics(BaseModel):
    """Of the busiest replica, except the mean, which is over all replicas."""

    mean: float
    minimum: float
    p50: float
    p75: float
    p90: float
    p95: float
    p99: float
    maximum: float
    deviation: float
    startup: float | None


class ResourceAdvice(BaseModel):
    """CPU in cores, memory in bytes. Per replica, except the gain."""

    request: float | None
    limit: float | None
    decision: Decision
    reason: Reason
    recommended: float | None
    # Null: leave the limit as it is.
    recommended_limit: float | None
    risk: Risk | None
    flags: list[Flag]
    usage: UsageStatistics | None
    # Freed request of all replicas; negative when more is needed.
    gain: float


class RecommendationRead(BaseModel):
    id: int
    cluster_id: str
    namespace: str
    workload_kind: str
    workload_name: str
    container: str
    replicas: float
    autoscaled: bool
    critical: bool
    days: float
    coverage_pct: float
    restarts: int
    oom_kills: int
    throttled_mean: float | None
    throttled_p95: float | None
    cpu: ResourceAdvice
    memory: ResourceAdvice


class RecommendationDetail(RecommendationRead):
    run: RunRead
    # Null when nothing should change, or the kind of workload has no such resource.
    yaml: str | None


class ResourceTotals(BaseModel):
    """Sums over all replicas. A container without a recommendation counts with its request."""

    request: float
    recommended: float
    freed: float
    added: float
    freed_by_risk: dict[Risk, float]
    by_decision: dict[Decision, int]


class NamespaceTotals(BaseModel):
    cluster_id: str
    namespace: str
    containers: int
    cpu_request: float
    cpu_gain: float
    memory_request: float
    memory_gain: float


class OptimizationSummary(BaseModel):
    kind: Literal["real", "synthetic"] | None
    runs: list[RunRead]
    containers: int
    workloads: int
    cpu: ResourceTotals
    memory: ResourceTotals
    # Average requests of the clusters over the same period; null if not measured.
    cluster_cpu_request: float | None
    cluster_memory_request: float | None
    throttled: int
    # Killed already, or more memory in use than requested.
    oom_risk: int
    no_recommendation: int
    namespaces: list[NamespaceTotals]


class Issue(StrEnum):
    THROTTLED = "throttled"
    OOM = "oom"
    NO_RECOMMENDATION = "no_recommendation"


class SortBy(StrEnum):
    CPU_GAIN = "cpu_gain"
    MEMORY_GAIN = "memory_gain"
    CPU_SHORTAGE = "cpu_shortage"
    MEMORY_SHORTAGE = "memory_shortage"
    NAME = "name"


class ContainerUsage(BaseModel):
    """Usage of one container for a chart. Null where nothing was measured."""

    bucket_seconds: int
    timestamps: list[datetime]
    cpu_average: list[float | None]
    cpu_busiest: list[float | None]
    memory_average: list[float | None]
    memory_busiest: list[float | None]
