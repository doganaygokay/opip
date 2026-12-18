from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.ingestion.contract import ClusterSlug
from app.models import ClusterEnvironment, SourceType

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=63)]
Percent = Annotated[int, Field(ge=1, le=100)]


class Hardware(BaseModel):
    """Optional description of the workers. Information only; capacity comes from metrics."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    worker_model: ShortText | None = None
    cpu_cores_per_node: float | None = Field(default=None, gt=0, le=10_000)
    memory_gib_per_node: float | None = Field(default=None, gt=0, le=100_000)


class ClusterSettings(BaseModel):
    """Fields that can be changed after creation."""

    model_config = ConfigDict(extra="forbid")

    display_name: Name
    description: Annotated[str, StringConstraints(max_length=2000)] | None = None
    environment: ClusterEnvironment
    network_zone: ShortText | None = None
    openshift_version: (
        Annotated[str, StringConstraints(pattern=r"^\d+\.\d+(\.\d+)?$", max_length=32)] | None
    ) = None
    group_name: ShortText | None = None
    timezone: str = "UTC"
    enabled: bool = True
    source_type: SourceType = SourceType.SYNTHETIC
    folder_path: Annotated[str, StringConstraints(max_length=1000)] | None = None
    auto_import: bool = False
    import_interval_minutes: int = Field(default=15, ge=1, le=10_080)
    cpu_warning_pct: Percent = 80
    memory_warning_pct: Percent = 80
    pod_warning_pct: Percent = 80
    headroom_pct: int = Field(default=20, ge=0, le=90)
    min_coverage_pct: Percent = 90
    hardware: Hardware | None = None

    @field_validator("description", "network_zone", "openshift_version", "group_name",
                     "folder_path", mode="before")  # fmt: skip
    @classmethod
    def _blank_is_none(cls, value: Any) -> Any:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("Unknown timezone")
        return value


class ClusterCreate(ClusterSettings):
    cluster_id: ClusterSlug


class ClusterUpdate(ClusterSettings):
    """Only the fields that are sent are changed."""

    display_name: Name = ""
    environment: ClusterEnvironment = ClusterEnvironment.NONPROD


class ClusterGroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class DatasetRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uid: UUID
    kind: str
    name: str


class ClusterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cluster_id: str
    display_name: str
    description: str | None
    environment: ClusterEnvironment
    network_zone: str | None
    openshift_version: str | None
    group: ClusterGroupRead | None
    timezone: str
    enabled: bool
    source_type: SourceType
    folder_path: str | None
    auto_import: bool
    import_interval_minutes: int
    last_import_success_at: datetime | None
    last_import_failure_at: datetime | None
    cpu_warning_pct: int
    memory_warning_pct: int
    pod_warning_pct: int
    headroom_pct: int
    min_coverage_pct: int
    hardware: Hardware | None
    active_dataset: DatasetRef | None
    created_at: datetime
    updated_at: datetime


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int

    @classmethod
    def build(cls, items: list[T], total: int, limit: int, offset: int) -> Self:
        return cls(items=items, total=total, limit=limit, offset=offset)


class SourceCheck(BaseModel):
    ok: bool
    message: str
    folder_path: str | None = None
    batches_found: int = 0
    batches_new: int = 0
    unreadable_manifests: int = 0
    files_found: int = 0
    supported_formats: list[str] = ["jsonl.gz"]
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None


class Folder(BaseModel):
    name: str
    path: str
    has_batches: bool


class FolderListing(BaseModel):
    root: str
    path: str
    folders: list[Folder]
    truncated: bool
