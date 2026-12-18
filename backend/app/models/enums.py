from enum import StrEnum


class MetricLevel(StrEnum):
    CLUSTER = "cluster"
    NODE = "node"
    WORKLOAD = "workload"
