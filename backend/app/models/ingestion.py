import math
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, one_of


class BatchStatus(StrEnum):
    IMPORTED = "imported"
    REJECTED = "rejected"


class ImportBatch(Base):
    """One manifest that was imported or rejected."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(one_of("status", BatchStatus), name="status"),
        Index(
            "uq_import_batches_manifest", "cluster_id", "batch_id", "manifest_sha256", unique=True
        ),
        Index("ix_import_batches_finished_at", "finished_at"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"))
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    batch_id: Mapped[str] = mapped_column(String(200))
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(Text)
    records_read: Mapped[int] = mapped_column(BigInteger, server_default="0")
    records_imported: Mapped[int] = mapped_column(BigInteger, server_default="0")
    records_duplicate: Mapped[int] = mapped_column(BigInteger, server_default="0")
    records_invalid: Mapped[int] = mapped_column(BigInteger, server_default="0")
    # First few invalid lines: [{"file": ..., "line": ..., "reason": ...}]
    invalid_samples: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime] = mapped_column(server_default=func.now())

    files: Mapped[list["ImportedFile"]] = relationship(order_by="ImportedFile.path")


class ImportedFile(Base):
    __tablename__ = "imported_files"
    __table_args__ = (Index("uq_imported_files_path", "batch_id", "path", unique=True),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(16))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    interval_seconds: Mapped[int]
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]


class DataQualityResult(Base):
    """Completeness of one dataset, cluster and level, recalculated after each import."""

    __tablename__ = "data_quality_results"

    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("clusters.id", ondelete="CASCADE"), primary_key=True
    )
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    level: Mapped[str] = mapped_column(String(16), primary_key=True)
    computed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    first_timestamp: Mapped[datetime]
    last_timestamp: Mapped[datetime]
    interval_seconds: Mapped[int]
    series_count: Mapped[int]
    expected_records: Mapped[int] = mapped_column(BigInteger)
    actual_records: Mapped[int] = mapped_column(BigInteger)
    suspect_records: Mapped[int] = mapped_column(BigInteger)
    gap_count: Mapped[int]
    # Longest gaps: [{"start": ..., "end": ...}] between consecutive observations.
    gaps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    missing_metrics: Mapped[list[str]] = mapped_column(ARRAY(String))

    @property
    def coverage_pct(self) -> float:
        """Rounded down, so 100 means that nothing is missing."""
        return math.floor(self.actual_records / self.expected_records * 10_000) / 100
