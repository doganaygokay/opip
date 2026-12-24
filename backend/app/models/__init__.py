"""ORM models. Import every model here so Alembic sees the full metadata."""

from app.models.auth import AuditEvent, AuthSession, AuthUser, Role, RoleGroup
from app.models.backtest import BacktestResult, BacktestRun
from app.models.base import Base
from app.models.cluster import Cluster, ClusterEnvironment, ClusterGroup, SourceType
from app.models.dataset import Dataset, DatasetKind
from app.models.enums import MetricLevel
from app.models.event import BusinessEvent, EventKind
from app.models.forecast import ForecastPoint, ForecastRun, ForecastSeries
from app.models.growth import (
    AppGroupMapping,
    IpPool,
    IpPoolCluster,
    IpPoolVersion,
    IpSnapshot,
    NamespaceHour,
    NamespaceLifecycle,
    SnapshotSource,
)
from app.models.ingestion import BatchStatus, DataQualityResult, ImportBatch, ImportedFile
from app.models.job import Job, JobStatus, JobType
from app.models.metric import (
    POINT_TABLES,
    ClusterMetric,
    MetricSeries,
    NodeMetric,
    WorkloadMetric,
)
from app.models.optimization import OptimizationRun, Recommendation

__all__ = [
    "POINT_TABLES",
    "AppGroupMapping",
    "AuditEvent",
    "AuthSession",
    "AuthUser",
    "BacktestResult",
    "BacktestRun",
    "Base",
    "BatchStatus",
    "BusinessEvent",
    "Cluster",
    "ClusterEnvironment",
    "ClusterGroup",
    "ClusterMetric",
    "DataQualityResult",
    "Dataset",
    "DatasetKind",
    "EventKind",
    "ForecastPoint",
    "ForecastRun",
    "ForecastSeries",
    "ImportBatch",
    "ImportedFile",
    "IpPool",
    "IpPoolCluster",
    "IpPoolVersion",
    "IpSnapshot",
    "Job",
    "JobStatus",
    "JobType",
    "MetricLevel",
    "MetricSeries",
    "NamespaceHour",
    "NamespaceLifecycle",
    "NodeMetric",
    "OptimizationRun",
    "Recommendation",
    "Role",
    "RoleGroup",
    "SnapshotSource",
    "SourceType",
    "WorkloadMetric",
]
