"""File format shared by every producer and the importer. See DATA_CONTRACT.md."""

from datetime import timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.models.enums import MetricLevel

SCHEMA_VERSION = "1.1"
SUPPORTED_MAJOR = "1"

ClusterSlug = Annotated[
    str, StringConstraints(max_length=63, pattern=r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
]
BatchId = Annotated[str, StringConstraints(max_length=200, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]


class ManifestFile(BaseModel):
    # Relative to the cluster folder. The importer also checks where it really leads.
    path: Annotated[str, StringConstraints(max_length=1000, pattern=r"^[A-Za-z0-9._/-]+$")]
    level: MetricLevel
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    bytes: int = Field(ge=1)
    record_count: int = Field(ge=0)
    interval_seconds: int = Field(ge=10, le=86_400)
    period_start: AwareDatetime
    period_end: AwareDatetime

    @model_validator(mode="after")
    def _check_period(self) -> "ManifestFile":
        if self.period_end <= self.period_start:
            raise ValueError("period_end must be after period_start")
        if self.period_end - self.period_start > timedelta(days=400):
            raise ValueError("a file must not cover more than 400 days")
        return self


class Manifest(BaseModel):
    """Unknown fields are ignored, so newer minor versions stay readable."""

    schema_version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+$")]
    batch_id: BatchId
    cluster_id: ClusterSlug
    source: Literal["synthetic", "ansible-awx"]
    dataset_id: str | None = None
    collection_started_at: AwareDatetime
    collection_finished_at: AwareDatetime
    status: Literal["complete"]
    record_count: int = Field(ge=0)
    files: list[ManifestFile] = Field(min_length=1, max_length=1000)
