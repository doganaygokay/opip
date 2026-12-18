from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from app.models import BatchStatus, JobStatus, JobType, MetricLevel
from app.schemas.cluster import DatasetRef
from app.synthetic.params import SyntheticParams


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: JobType
    # What the job works on: a cluster identifier or a dataset name.
    subject: str | None = Field(default=None, validation_alias=AliasPath("params", "subject"))
    status: JobStatus
    progress: float
    message: str | None
    result: dict[str, Any] | None
    error: str | None
    cancel_requested: bool
    attempts: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    # Try batches again that were rejected earlier, e.g. after repairing a file.
    retry_rejected: bool = True


class ImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_id: str
    cluster_id: str
    source: str | None
    status: BatchStatus
    reason: str | None
    records_read: int
    records_imported: int
    records_duplicate: int
    records_invalid: int
    started_at: datetime
    finished_at: datetime
    job_id: UUID | None


class ImportedFileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    path: str
    level: MetricLevel
    size_bytes: int
    interval_seconds: int
    period_start: datetime
    period_end: datetime


class InvalidSample(BaseModel):
    file: str
    line: int
    reason: str


class ImportBatchDetail(ImportBatchRead):
    files: list[ImportedFileRead]
    invalid_samples: list[InvalidSample]


class Estimate(BaseModel):
    records: int
    database_bytes: int
    max_records: int


class GenerateResponse(BaseModel):
    dataset_uid: UUID
    job: JobRead


class SyntheticDataset(BaseModel):
    uid: UUID
    name: str
    created_at: datetime
    parameters: SyntheticParams
    job: JobRead | None
    # Stored measurements, over all attempts of the job.
    records: int
    # Clusters that currently show this dataset.
    active_for: list[str]


class Gap(BaseModel):
    start: datetime
    end: datetime


class LevelQuality(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    level: MetricLevel
    computed_at: datetime
    first_timestamp: datetime
    last_timestamp: datetime
    interval_seconds: int
    series_count: int
    expected_records: int
    actual_records: int
    coverage_pct: float
    suspect_records: int
    gap_count: int
    gaps: list[Gap]
    missing_metrics: list[str]


class ClusterQuality(BaseModel):
    cluster_id: str
    display_name: str
    dataset: DatasetRef | None
    source_folder: str | None
    last_import_success_at: datetime | None
    min_coverage_pct: int
    # Null for synthetic data, which has a fixed end by design.
    stale: bool | None
    batches_imported: int
    batches_rejected: int
    records_invalid: int
    records_duplicate: int
    levels: list[LevelQuality]


class ClusterSummary(BaseModel):
    """Latest observation of every cluster-level metric, unless it stopped hours before the rest."""

    cluster_id: str
    display_name: str
    environment: str
    enabled: bool
    dataset: DatasetRef | None
    timestamp: datetime | None
    # Null for synthetic data, which has a fixed end by design, and without data.
    stale: bool | None
    # Metric name to value, in the unit of DATA_CONTRACT.md. Metrics without data are absent.
    values: dict[str, float]
    cpu_warning_pct: int
    memory_warning_pct: int
    pod_warning_pct: int
