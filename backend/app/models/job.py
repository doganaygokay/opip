from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Index, String, Text, false, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, one_of


class JobType(StrEnum):
    GENERATE = "generate"
    IMPORT = "import"
    DELETE_DATASET = "delete_dataset"
    FORECAST = "forecast"
    BACKTEST = "backtest"
    OPTIMIZE = "optimize"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE = "status IN ('queued', 'running')"


class Job(Base):
    """A unit of background work. The table is the queue; see app/workers."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(one_of("type", JobType), name="type"),
        CheckConstraint(one_of("status", JobStatus), name="status"),
        # At most one queued or running job per key, e.g. one import per cluster.
        Index(
            "uq_jobs_active_dedupe_key", "dedupe_key", unique=True, postgresql_where=text(ACTIVE)
        ),
        Index("ix_jobs_active_created_at", "created_at", postgresql_where=text(ACTIVE)),
        Index("ix_jobs_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    dedupe_key: Mapped[str | None] = mapped_column(String(200))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[float] = mapped_column(server_default="0")
    message: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(server_default=false())
    attempts: Mapped[int] = mapped_column(server_default="0")
    worker_id: Mapped[str | None] = mapped_column(String(100))
    heartbeat_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
