"""What a group uses. The environments are added at each moment first; statistics come afterwards,
so peaks at different hours are never added up. A missing value stays missing."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np

Samples = Mapping[datetime, float]
# (namespace, workload, container) and (namespace, workload), as workload_kind/workload_name.
ContainerKey = tuple[str, str, str]
WorkloadKey = tuple[str, str]


def namespace_totals(
    per_replica: Mapping[ContainerKey, Samples] | None, replicas: Mapping[WorkloadKey, Samples]
) -> dict[str, dict[datetime, float]]:
    """Σ value per replica x running replicas, per namespace and moment. Without `per_replica` the
    replicas alone: pods are counted per workload, never per container.

    A moment where a value has no replica count is missing for the namespace, never zero.
    """
    totals: dict[str, dict[datetime, float]] = defaultdict(dict)
    broken: dict[str, set[datetime]] = defaultdict(set)
    if per_replica is None:
        for (namespace, _), samples in replicas.items():
            for at, count in samples.items():
                totals[namespace][at] = totals[namespace].get(at, 0.0) + count
        return dict(totals)
    for (namespace, workload, _), samples in per_replica.items():
        counts = replicas.get((namespace, workload), {})
        for at, value in samples.items():
            if at not in counts:
                broken[namespace].add(at)
                continue
            totals[namespace][at] = totals[namespace].get(at, 0.0) + value * counts[at]
    return {
        namespace: {at: value for at, value in values.items() if at not in broken[namespace]}
        for namespace, values in totals.items()
    }


def group_totals(namespaces: Mapping[str, Samples]) -> dict[datetime, float]:
    """The sum over the environments at each moment where every environment that existed then was
    measured. An environment exists from its first to its last measurement."""
    spans = {name: (min(values), max(values)) for name, values in namespaces.items() if values}
    moments = sorted({at for values in namespaces.values() for at in values})
    result: dict[datetime, float] = {}
    for at in moments:
        needed = [name for name, (first, last) in spans.items() if first <= at <= last]
        if all(at in namespaces[name] for name in needed):
            result[at] = sum(namespaces[name][at] for name in needed)
    return result


@dataclass(frozen=True)
class Summary:
    mean: float | None
    median: float | None
    p90: float | None
    p95: float | None
    maximum: float | None
    samples: int
    # Measured moments over the moments of the period.
    coverage: float


def summarise(totals: Samples, expected: int) -> Summary:
    if not totals:
        return Summary(None, None, None, None, None, 0, 0.0)
    values = np.fromiter(totals.values(), dtype=np.float64)
    p50, p90, p95 = np.percentile(values, [50, 90, 95])
    return Summary(
        mean=float(values.mean()),
        median=float(p50),
        p90=float(p90),
        p95=float(p95),
        maximum=float(values.max()),
        samples=len(values),
        coverage=min(1.0, len(values) / expected) if expected > 0 else 0.0,
    )


@dataclass(frozen=True)
class Typical:
    """Across groups, each group weighing the same."""

    mean: float | None
    median: float | None
    groups: int  # with measurements, the empty ones included
    measured_empty: int  # measured, and zero all the time
    without_data: int


def typical(summaries: Sequence[Summary]) -> Typical:
    measured = [item for item in summaries if item.mean is not None]
    means = np.array([item.mean for item in measured], dtype=np.float64)
    empty = sum(1 for item in measured if item.maximum == 0)
    if not len(means):
        return Typical(None, None, 0, 0, len(summaries))
    return Typical(
        float(means.mean()),
        float(np.median(means)),
        len(measured),
        empty,
        len(summaries) - len(measured),
    )
