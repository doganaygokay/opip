"""Detailed workloads: container sizes, autoscaling, throttling, memory leaks and restarts."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import numpy as np
import numpy.typing as npt

from app.synthetic.noise import hourly_ar1
from app.synthetic.params import ClusterParams, SyntheticParams

Floats = npt.NDArray[np.float64]
Sizing = Literal["over", "right", "under"]

GIB = 1024**3
MIB = 1024**2
# Share of the cluster's initial demand that belongs to detailed workloads.
DETAILED_SHARE = 0.4
APPS = (
    "api-gateway",
    "auth",
    "billing",
    "catalog",
    "customer",
    "document",
    "inventory",
    "notification",
    "order",
    "payment",
    "pricing",
    "reporting",
    "search",
    "session",
)
SIDECARS = ("proxy", "log-agent")


@dataclass
class Container:
    """All values are per replica. Usage is the average over the replicas, *_max the highest."""

    name: str
    sizing: Sizing
    cpu_request: float
    cpu_limit: float
    memory_request: float
    memory_limit: float
    cpu_usage: Floats
    cpu_usage_max: Floats
    throttled: Floats
    memory_usage: Floats
    memory_usage_max: Floats
    restarts: Floats
    oom_kills: Floats
    leak_days: float | None = None


@dataclass
class Workload:
    namespace: str
    kind: str
    name: str
    base_replicas: int
    replicas: Floats
    days: Floats
    containers: list[Container] = field(default_factory=list)

    def _per_replica(self, attribute: str) -> Any:
        return sum(getattr(container, attribute) for container in self.containers)

    @property
    def base_cpu_request(self) -> float:
        return float(self.base_replicas * self._per_replica("cpu_request"))

    @property
    def base_memory_request(self) -> float:
        return float(self.base_replicas * self._per_replica("memory_request"))

    @property
    def total_cpu_request(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("cpu_request"))

    @property
    def total_cpu_limit(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("cpu_limit"))

    @property
    def total_cpu_usage(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("cpu_usage"))

    @property
    def total_memory_request(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("memory_request"))

    @property
    def total_memory_limit(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("memory_limit"))

    @property
    def total_memory_usage(self) -> Floats:
        return np.asarray(self.replicas * self._per_replica("memory_usage"))

    def series(
        self, stride: int, cpu_scale: Floats, memory_scale: Floats
    ) -> Iterator[tuple[str, dict[str, str], Floats]]:
        """Yield metric name, labels and values at every stride-th step."""
        labels = {
            "namespace": self.namespace,
            "workload_kind": self.kind,
            "workload_name": self.name,
        }
        steps = len(self.replicas) // stride
        cpu, memory = cpu_scale[::stride], memory_scale[::stride]
        yield "workload_replicas", labels, self.replicas[::stride].copy()
        for c in self.containers:
            own = labels | {"container": c.name}
            yield "container_cpu_request", own, np.full(steps, c.cpu_request)
            yield "container_cpu_limit", own, np.full(steps, c.cpu_limit)
            yield "container_cpu_usage", own, c.cpu_usage[::stride] * cpu
            yield "container_cpu_usage_max", own, c.cpu_usage_max[::stride] * cpu
            yield "container_cpu_throttled", own, c.throttled[::stride].copy()
            yield "container_memory_request", own, np.full(steps, c.memory_request)
            yield "container_memory_limit", own, np.full(steps, c.memory_limit)
            yield "container_memory_working_set", own, c.memory_usage[::stride] * memory
            yield "container_memory_working_set_max", own, c.memory_usage_max[::stride] * memory
            # Counted over the interval, so nothing is lost at a coarser resolution.
            yield "container_restarts", own, c.restarts.reshape(steps, stride).sum(axis=1)
            yield "container_oom_kills", own, c.oom_kills.reshape(steps, stride).sum(axis=1)

    def anomalies(self, to_time: Callable[[float], str]) -> Iterator[dict[str, Any]]:
        for container in self.containers:
            if container.leak_days:
                yield {
                    "kind": "memory_leak",
                    "namespace": self.namespace,
                    "workload": self.name,
                    "container": container.name,
                    "days_until_oom_kill": container.leak_days,
                    "oom_kills": [to_time(day) for day in self.days[container.oom_kills > 0]],
                }

    def truth(self) -> Iterator[dict[str, Any]]:
        for c in self.containers:
            yield {
                "namespace": self.namespace,
                "workload": self.name,
                "container": c.name,
                "sizing": c.sizing,
                "cpu_request": c.cpu_request,
                "cpu_usage_mean": float(c.cpu_usage.mean()),
                "memory_request": c.memory_request,
                "memory_usage_mean": float(c.memory_usage.mean()),
            }


def build_workloads(
    params: SyntheticParams,
    cluster: ClusterParams,
    rng: np.random.Generator,
    days: Floats,
    season: Floats,
    usage_factor: Floats,
    progress: Callable[[float], None],
) -> list[Workload]:
    count = params.deployments
    if not count:
        return []
    weights = rng.lognormal(0, 0.7, count)
    shares = DETAILED_SHARE * weights / weights.sum()
    sizings = _sizings(params, count, rng)
    leaking = set(rng.choice(count, size=round(0.05 * count), replace=False).tolist())
    groups = max(1, min(cluster.namespaces, count) // 3)
    workloads = []
    for index, share in enumerate(shares.tolist()):
        progress(index / count)
        kind = "Deployment" if rng.random() < 0.85 else "StatefulSet"
        replicas = int(min(max(cluster.pods * share, 1), 10))
        autoscaled = kind == "Deployment" and replicas >= 2 and rng.random() < 0.3
        if autoscaled:
            # An autoscaler follows the load between 60% and 160% of the base size.
            actual = np.ceil(replicas * np.clip(season * usage_factor, 0.6, 1.6) - 1e-9)
        else:
            actual = np.full(len(days), float(replicas))
        app = APPS[index % len(APPS)]
        workload = Workload(
            namespace=f"app-{index % groups + 1:02d}-{('dev', 'test', 'uat')[index // groups % 3]}",
            kind=kind,
            name=f"{app}-{index + 1:03d}",
            base_replicas=replicas,
            replicas=actual,
            days=days,
        )
        cpu = cluster.cpu_request * share / replicas
        memory = cluster.memory_request_gib * GIB * share / replicas
        load = season * usage_factor * replicas / actual
        workload.containers.append(
            _container(params, rng, days, load, app, sizings[index], cpu, memory, index in leaking)
        )
        workload.containers += [
            # A sidecar is a tenth of the size of the main container.
            _container(params, rng, days, load, name, "right", cpu / 10, memory / 10, False)
            for name in SIDECARS[: params.containers_per_deployment - 1]
        ]
        workloads.append(workload)
    return workloads


def _sizings(params: SyntheticParams, count: int, rng: np.random.Generator) -> list[Sizing]:
    under = round(count * params.under_provisioned_pct / 100)
    over = round((count - under) * params.over_allocation_pct / (params.over_allocation_pct + 50))
    sizings: list[Sizing] = ["right"] * count
    sizings[:under] = cast("list[Sizing]", ["under"] * under)
    sizings[under : under + over] = cast("list[Sizing]", ["over"] * over)
    return [sizings[i] for i in rng.permutation(count)]


def _container(
    params: SyntheticParams,
    rng: np.random.Generator,
    days: Floats,
    load: Floats,
    name: str,
    sizing: Sizing,
    cpu: float,
    memory: float,
    leaking: bool,
) -> Container:
    cpu_request = max(0.01, round(cpu, 2))
    memory_request = float(max(16, round(memory / MIB)) * MIB)
    cpu_limit = round(cpu_request * (1.25 if sizing == "under" else 3), 4)
    memory_limit = float(round(memory_request * (1.1 if sizing == "under" else 1.5)))

    if sizing == "over":
        # Scattered around the configured over-allocation.
        cpu_ratio = 1 / (1 + params.over_allocation_pct / 100 * rng.uniform(1, 1.8))
        memory_ratio = min(cpu_ratio * 1.3, 0.7)
    elif sizing == "under":
        cpu_ratio, memory_ratio = rng.uniform(1.05, 1.3), rng.uniform(0.95, 1.05)
    else:
        cpu_ratio, memory_ratio = rng.uniform(0.6, 0.75), rng.uniform(0.7, 0.8)

    noise = hourly_ar1(rng, days)
    demand = cpu_request * cpu_ratio * load * np.exp(params.noise * noise)
    usage = np.minimum(demand, cpu_limit)
    spread = 1 + 0.3 * np.abs(rng.standard_normal(len(days))) * (0.2 + params.noise)
    # Throttling starts before the average reaches the limit, because load is uneven in time.
    throttled = np.clip((demand - 0.8 * cpu_limit) / demand, 0, 1)

    restarts = (rng.random(len(days)) < 0.01 * (days[1] - days[0])).astype(np.float64)
    oom_kills = np.zeros(len(days))
    leak_days = None
    if leaking:
        leak_days = round(float(rng.uniform(3, 10)), 2)
        phase = (days / leak_days + rng.uniform(0, 1)) % 1
        start = memory_request * 0.5
        memory_usage = start + (memory_limit - start) * phase
        oom_kills[1:] = np.diff(phase) < 0
        restarts = restarts + oom_kills
    else:
        variation = 1 + 0.2 * (np.minimum(load, 2) - 1)
        memory_usage = (
            memory_request * memory_ratio * variation * np.exp(0.3 * params.noise * noise)
        )
    memory_usage = np.minimum(memory_usage, memory_limit)

    return Container(
        name=name,
        sizing=sizing,
        cpu_request=cpu_request,
        cpu_limit=cpu_limit,
        memory_request=memory_request,
        memory_limit=memory_limit,
        cpu_usage=usage,
        cpu_usage_max=np.minimum(usage * spread, cpu_limit),
        throttled=throttled,
        memory_usage=memory_usage,
        memory_usage_max=np.minimum(memory_usage * (1 + 0.2 * (spread - 1)), memory_limit),
        restarts=restarts,
        oom_kills=oom_kills,
        leak_days=leak_days,
    )
