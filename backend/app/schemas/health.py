from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness: the process is up. Says nothing about dependencies."""

    status: Literal["ok"] = "ok"
    version: str
    environment: str
    server_time: datetime


class DatabaseCheck(BaseModel):
    status: Literal["ok", "unavailable"]
    latency_ms: float | None = None
    server_version: str | None = None


class MigrationCheck(BaseModel):
    status: Literal["ok", "out_of_date", "unknown"]
    current_revision: str | None = None
    expected_revision: str | None = None


class ReadinessResponse(BaseModel):
    """Readiness: the API can serve requests that need the database."""

    status: Literal["ready", "not_ready"]
    database: DatabaseCheck
    migrations: MigrationCheck
