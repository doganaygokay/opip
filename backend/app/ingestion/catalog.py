"""The metrics OPIP accepts. DATA_CONTRACT.md documents the same list."""

from dataclasses import dataclass
from types import MappingProxyType

from app.models.enums import MetricLevel

LABELS = ("node", "node_role", "namespace", "workload_kind", "workload_name", "container")
_NODE = ("node",)
# The pool a node belongs to (DATA_CONTRACT.md). Capacity counts only worker nodes; the others are
# collected for the health of the cluster. Files of version 1.0 had worker nodes only.
NODE_ROLES = ("control-plane", "infra", "worker", "other")
DEFAULT_NODE_ROLE = "worker"
_WORKLOAD = ("namespace", "workload_kind", "workload_name")
_CONTAINER = (*_WORKLOAD, "container")


@dataclass(frozen=True, slots=True)
class Metric:
    name: str
    level: MetricLevel
    unit: str
    labels: tuple[str, ...]


def _metrics(
    level: MetricLevel, labels: tuple[str, ...], **names_by_unit: tuple[str, ...]
) -> list[Metric]:
    return [
        Metric(name, level, unit, labels) for unit, names in names_by_unit.items() for name in names
    ]


CATALOG: MappingProxyType[str, Metric] = MappingProxyType(
    {
        metric.name: metric
        for metric in (
            *_metrics(
                MetricLevel.CLUSTER,
                (),
                cores=(
                    "cluster_cpu_allocatable",
                    "cluster_cpu_request",
                    "cluster_cpu_limit",
                    "cluster_cpu_usage",
                ),
                bytes=(
                    "cluster_memory_allocatable",
                    "cluster_memory_request",
                    "cluster_memory_limit",
                    "cluster_memory_working_set",
                ),
                count=(
                    "cluster_pods_running",
                    "cluster_pods_pending",
                    "cluster_pods_max",
                    "cluster_workers_ready",
                    "cluster_workers_total",
                    "cluster_nodes_ready",
                    "cluster_nodes_total",
                    "cluster_namespaces",
                ),
            ),
            *_metrics(
                MetricLevel.NODE,
                _NODE,
                cores=("node_cpu_allocatable", "node_cpu_request", "node_cpu_usage"),
                bytes=("node_memory_allocatable", "node_memory_request", "node_memory_usage"),
                count=("node_pods", "node_pods_max", "node_ready"),
            ),
            *_metrics(
                MetricLevel.WORKLOAD,
                _CONTAINER,
                cores=(
                    "container_cpu_request",
                    "container_cpu_limit",
                    "container_cpu_usage",
                    "container_cpu_usage_max",
                ),
                bytes=(
                    "container_memory_request",
                    "container_memory_limit",
                    "container_memory_working_set",
                    "container_memory_working_set_max",
                ),
                ratio=("container_cpu_throttled",),
                count=("container_restarts", "container_oom_kills"),
            ),
            *_metrics(MetricLevel.WORKLOAD, _WORKLOAD, count=("workload_replicas",)),
            # Unix time of metadata.creationTimestamp; kept as namespace lifecycles too.
            *_metrics(MetricLevel.WORKLOAD, ("namespace",), seconds=("namespace_created",)),
        )
    }
)


def names_for(level: MetricLevel) -> set[str]:
    return {metric.name for metric in CATALOG.values() if metric.level is level}


# Metrics that are forecast, with the capacity each one is compared with.
FORECAST_TARGETS = {
    "cluster_cpu_request": "cluster_cpu_allocatable",
    "cluster_cpu_usage": "cluster_cpu_allocatable",
    "cluster_memory_request": "cluster_memory_allocatable",
    "cluster_memory_working_set": "cluster_memory_allocatable",
    "cluster_pods_running": "cluster_pods_max",
}
WORKERS = "cluster_workers_total"
