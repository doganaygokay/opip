"""Generator input: validated, and complete enough to reproduce a dataset."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.ingestion.contract import ClusterSlug


class Scenario(StrEnum):
    STABLE = "stable"
    SLOW_GROWTH = "slow_growth"
    RAPID_GROWTH = "rapid_growth"
    HIGHLY_SEASONAL = "highly_seasonal"
    TEMPORARY_PEAKS = "temporary_peaks"
    PERMANENT_MIGRATION = "permanent_migration"
    ACTIVE_ACTIVE_IMBALANCE = "active_active_imbalance"
    OVER_PROVISIONED = "over_provisioned"
    UNDER_PROVISIONED = "under_provisioned"
    DATA_QUALITY_PROBLEMS = "data_quality_problems"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ClusterParams(_Strict):
    cluster_id: ClusterSlug
    worker_nodes: int = Field(default=8, ge=2, le=200)
    cpu_per_node: float = Field(default=60, gt=0, le=1000, description="Allocatable cores")
    memory_gib_per_node: float = Field(default=240, gt=0, le=10_000, description="Allocatable GiB")
    max_pods_per_node: int = Field(default=250, ge=10, le=1000)
    cpu_request: float = Field(default=280, gt=0, le=100_000, description="Cores at the start")
    memory_request_gib: float = Field(default=950, gt=0, le=1_000_000)
    pods: int = Field(default=1500, ge=10, le=100_000)
    namespaces: int = Field(default=180, ge=1, le=10_000)
    cpu_growth_per_day: float = Field(default=1.2, ge=-1000, le=1000)
    memory_growth_gib_per_day: float = Field(default=4, ge=-10_000, le=10_000)
    pod_growth_per_day: float = Field(default=5, ge=-1000, le=1000)
    traffic_weight: float = Field(default=1, gt=0, le=10, description="Relative share of traffic")


class SyntheticParams(_Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    scenario: Scenario = Scenario.SLOW_GROWTH
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    days: int = Field(default=28, ge=14, le=365)
    # Exclusive end of the history; the last full hour when omitted.
    end_at: AwareDatetime | None = None
    resolution_minutes: Literal[5, 15, 60] = 15
    workload_resolution_minutes: Literal[5, 15, 60] = 60
    timezone: str = "UTC"

    deployments: int = Field(default=30, ge=0, le=500, description="Detailed workloads per cluster")
    containers_per_deployment: int = Field(default=1, ge=1, le=3)

    daily_seasonality: float = Field(default=0.5, ge=0, le=1)
    weekly_seasonality: float = Field(default=0.4, ge=0, le=1)
    noise: float = Field(default=0.05, ge=0, le=0.5)
    over_allocation_pct: float = Field(default=100, ge=0, le=1000)
    under_provisioned_pct: float = Field(default=10, ge=0, le=100)
    peaks_per_month: float = Field(default=2, ge=0, le=60)
    events_per_month: float = Field(default=2, ge=0, le=60)

    missing_pct: float = Field(default=1, ge=0, le=50)
    duplicate_pct: float = Field(default=0, ge=0, le=20)
    invalid_pct: float = Field(default=0, ge=0, le=20)

    clusters: list[ClusterParams] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _check(self) -> "SyntheticParams":
        if self.timezone not in available_timezones():
            raise ValueError("Unknown timezone")
        if self.workload_resolution_minutes < self.resolution_minutes:
            raise ValueError("Workload resolution must not be finer than the metric resolution")
        ids = [cluster.cluster_id for cluster in self.clusters]
        if len(set(ids)) != len(ids):
            raise ValueError("Cluster identifiers must be different")
        for cluster in self.clusters:
            if self.deployments > cluster.pods * 0.3:
                raise ValueError(
                    f"{cluster.cluster_id} needs at least {int(self.deployments / 0.3) + 1} pods "
                    f"for {self.deployments} detailed deployments"
                )
            for name, start, growth in (
                ("CPU request", cluster.cpu_request, cluster.cpu_growth_per_day),
                ("Memory request", cluster.memory_request_gib, cluster.memory_growth_gib_per_day),
                ("Pod count", cluster.pods, cluster.pod_growth_per_day),
            ):
                if start + growth * self.days < 0.6 * start:
                    raise ValueError(
                        f"{name} of {cluster.cluster_id} would fall below 60% of its start value"
                    )
        if self.end_at is None:
            self.end_at = datetime.now(UTC)
        self.end_at = self.end_at.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        if self.end_at > datetime.now(UTC) + timedelta(minutes=1):
            raise ValueError("History cannot end in the future")
        return self

    def estimated_records(self) -> int:
        """Upper bound, apart from nodes added by events: ignores missing data."""
        steps = self.days * 24 * 60 // self.resolution_minutes
        workload_steps = self.days * 24 * 60 // self.workload_resolution_minutes
        workload_series = self.deployments * (1 + 11 * self.containers_per_deployment)
        return sum(
            steps * (14 + 9 * cluster.worker_nodes) + workload_steps * workload_series
            for cluster in self.clusters
        )


# Measured on imported datasets: row, primary key and page overhead.
BYTES_PER_RECORD = 100
