"""How many more application groups fit into a cluster, with room kept for young groups (ADR 017).

Young groups use little until their teams deploy, so they would pull an average down. Groups are
therefore split by the age of their oldest namespace: groups at least `maturity_days` old give the
reference profile, younger ones are expected to grow to it. What they still need is set aside before
the remaining budget is divided by the profile.

    budget[r]    = allocatable[r] x (100 - safety_pct) / 100
    extra[r]     = sum over young groups of max(0, average[r] - current[g, r])
    remaining[r] = budget[r] - load[r] - extra[r]
    fits[r]      = floor(max(0, remaining[r]) / average[r])
    groups       = min over CPU, memory and pods of fits[r]
    namespaces   = groups x mean namespaces of a mature group, rounded half up

Each kind (request, usage, limit) is calculated alone: load, average and extra come from that kind.
Pods are the same in all three. Nothing here rounds an intermediate value. Pure functions; the
service gathers the values (app/services/growth.py).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import floor, fsum
from typing import Literal

Kind = Literal["request", "usage", "limit"]
ResourceName = Literal["cpu", "memory", "pods"]
KINDS: tuple[Kind, ...] = ("request", "usage", "limit")
RESOURCES: tuple[ResourceName, ...] = ("cpu", "memory", "pods")
# A quotient of whole numbers computed in floating point may land just below the whole number.
_NOISE = 1e-9


def key_of(kind: Kind, resource: ResourceName) -> str:
    """The value a kind uses for a resource: pods are the same for all kinds."""
    return "pods" if resource == "pods" else f"{resource}_{kind}"


@dataclass(frozen=True)
class Group:
    """An application group as it exists at the moment of the data."""

    name: str
    # Earliest creation time of its current namespaces; None when no creation time is known.
    opened: datetime | None
    namespaces: int
    # Value at the moment of the data, by key_of; a key that is missing has no measurement.
    current: Mapping[str, float]
    # Time-weighted mean over the period and the number of hours it is made of, by key_of.
    reference: Mapping[str, tuple[float, int]]
    # Every container of the group has a CPU and a memory limit. Without, its limit is unknown,
    # never zero.
    limits_defined: bool = True


@dataclass(frozen=True)
class Classified:
    mature: tuple[Group, ...]
    young: tuple[Group, ...]
    unknown: tuple[Group, ...]


def classify(groups: Sequence[Group], now: datetime, maturity_days: int) -> Classified:
    """A group is mature when its oldest namespace is at least maturity_days old. Its members get no
    age filter of their own: a mature group counts with all of them."""
    threshold = timedelta(days=maturity_days)
    mature, young, unknown = [], [], []
    for group in groups:
        if group.opened is None:
            unknown.append(group)
        elif now - group.opened >= threshold:
            mature.append(group)
        else:
            young.append(group)
    return Classified(tuple(mature), tuple(young), tuple(unknown))


@dataclass(frozen=True)
class Reference:
    """The mean of the mature groups' means: each group weighs the same."""

    mean: float | None
    groups: int
    samples: int


def reference(mature: Sequence[Group], kind: Kind, resource: ResourceName) -> Reference:
    key = key_of(kind, resource)
    found = [
        group.reference[key]
        for group in mature
        if key in group.reference
        and (kind != "limit" or resource == "pods" or group.limits_defined)
    ]
    if not found:
        return Reference(None, 0, 0)
    return Reference(
        fsum(mean for mean, _ in found) / len(found),
        len(found),
        sum(samples for _, samples in found),
    )


def namespaces_per_group(mature: Sequence[Group]) -> float | None:
    """Mean number of current namespaces of a mature group, from the groups themselves."""
    if not mature:
        return None
    return fsum(group.namespaces for group in mature) / len(mature)


def group_current(
    names: Sequence[str],
    values: Mapping[tuple[str, str], float],
    metrics: Mapping[str, str],
    *,
    replicas: str,
    measured_only: Collection[str],
) -> dict[str, float]:
    """The current value of a group per key, from (namespace, metric) values of one hour.

    A namespace that runs no pod (no replicas, or replicas measured as zero) adds a measured zero.
    Requests and limits that are not set add zero. Usage missing while pods run is missing: the
    key is left out, so no number is made from it.
    """
    totals: dict[str, float] = {}
    for key, metric in metrics.items():
        parts: list[float] = []
        for name in names:
            value = values.get((name, metric))
            if value is not None:
                parts.append(value)
            elif not values.get((name, replicas)):
                parts.append(0.0)
            elif metric in measured_only:
                break
            else:
                parts.append(0.0)
        else:
            totals[key] = fsum(parts)
    return totals


@dataclass(frozen=True)
class ResourceResult:
    resource: ResourceName
    allocatable: float | None
    budget: float | None
    load: float | None
    average: float | None
    extra: float | None
    # budget - load - extra; negative when the budget is exceeded.
    remaining: float | None
    fits: int | None
    # Why no number: no_reference, zero_average, no_capacity, no_load, no_current, undefined_limits.
    problem: str | None


@dataclass(frozen=True)
class Scenario:
    kind: Kind
    groups: int | None
    namespaces: int | None
    limited_by: tuple[ResourceName, ...]
    resources: tuple[ResourceResult, ...]
    # Why the scenario has no number: no_mature_groups, or a resource's problem.
    problems: tuple[str, ...]


def _resource(
    kind: Kind,
    resource: ResourceName,
    *,
    allocatable: float | None,
    load: float | None,
    classified: Classified,
    safety_pct: float,
) -> ResourceResult:
    key = key_of(kind, resource)
    average = reference(classified.mature, kind, resource).mean
    budget = None if allocatable is None else allocatable * (100 - safety_pct) / 100
    problem = None
    extra = None
    if (
        kind == "limit"
        and resource != "pods"
        and any(not group.limits_defined for group in classified.young)
    ):
        problem = "undefined_limits"
    elif any(key not in group.current for group in classified.young):
        problem = "no_current"
    elif average is not None:
        # Each young group alone: one that already uses more than the average needs nothing, and
        # does not lower what another one needs.
        extra = fsum(max(0.0, average - group.current[key]) for group in classified.young)
    if average is None:
        problem = "no_reference"
    elif average <= 0:
        problem = "zero_average"
    elif allocatable is None:
        problem = "no_capacity"
    elif load is None:
        problem = "no_load"
    remaining = None
    fits = None
    if budget is not None and load is not None and extra is not None:
        remaining = budget - load - extra
    if problem is None and remaining is not None and average is not None:
        fits = floor(max(0.0, remaining) / average + _NOISE)
    return ResourceResult(
        resource=resource,
        allocatable=allocatable,
        budget=budget,
        load=load,
        average=average,
        extra=extra,
        remaining=remaining,
        fits=fits,
        problem=problem,
    )


def scenario(
    kind: Kind,
    *,
    allocatable: Mapping[ResourceName, float | None],
    load: Mapping[ResourceName, float | None],
    classified: Classified,
    safety_pct: float,
) -> Scenario:
    """`load` is the whole cluster at the moment of the data, young and unknown groups and system
    workloads included, so nothing of theirs is subtracted twice."""
    if not 0 <= safety_pct < 100:
        raise ValueError("safety_pct must be at least 0 and below 100")
    results = tuple(
        _resource(
            kind,
            resource,
            allocatable=allocatable.get(resource),
            load=load.get(resource),
            classified=classified,
            safety_pct=safety_pct,
        )
        for resource in RESOURCES
    )
    problems = [] if classified.mature else ["no_mature_groups"]
    problems += [f"{item.problem}:{item.resource}" for item in results if item.problem]
    if problems:
        return Scenario(kind, None, None, (), results, tuple(problems))
    fits = {item.resource: item.fits for item in results if item.fits is not None}
    groups = min(fits.values())
    # There are mature groups, so there is a mean.
    per_group = namespaces_per_group(classified.mature) or 0.0
    return Scenario(
        kind=kind,
        groups=groups,
        namespaces=floor(groups * per_group + 0.5),
        limited_by=tuple(resource for resource in RESOURCES if fits[resource] == groups),
        resources=results,
        problems=(),
    )
