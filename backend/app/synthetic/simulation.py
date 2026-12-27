"""Simulates one cluster.

Cluster totals are the sum of detailed workloads and a background that stands for everything else,
so node values add up to the cluster and workloads never exceed it. Requests change in steps (at
deployments); usage follows daily and weekly cycles with correlated noise.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt

from app.models.enums import MetricLevel
from app.synthetic.events import describe, schedule
from app.synthetic.noise import hourly_ar1
from app.synthetic.params import ClusterParams, SyntheticParams
from app.synthetic.workloads import Workload, build_workloads

Floats = npt.NDArray[np.float64]
Flags = npt.NDArray[np.bool_]
Indices = npt.NDArray[np.intp]

GIB = 1024**3
THRESHOLDS = (70, 80, 90, 100)
# The scheduler cannot fill a cluster completely; demand above this share becomes pending.
MAX_SCHEDULABLE = 0.97
MAX_EXTRAPOLATION_DAYS = 5 * 365
# Young application groups (ADR 017): a fifth of the groups, opened 3 to 25 days before the end,
# deploy 2 to 20 days after that; only in histories long enough to have mature groups as well.
YOUNG_SHARE = 0.2
YOUNG_MIN_DAYS = 45
YOUNG_OPENED_DAYS_AGO = (3.0, 25.0)
YOUNG_DEPLOY_AFTER_DAYS = (2.0, 20.0)


def group_of(namespace: str) -> str:
    """The application group of a synthetic namespace: app-01-dev belongs to app-01."""
    return namespace.rsplit("-", 1)[0]


@dataclass(slots=True)
class YoungGroup:
    # Days after the start of the simulation.
    opened: float
    created: dict[str, float]
    deployed: float


@dataclass(frozen=True, slots=True)
class Series:
    metric: str
    labels: dict[str, str]
    # NaN marks a missing observation. It is never written.
    values: Floats


@dataclass(frozen=True, slots=True)
class Frame:
    level: MetricLevel
    interval_seconds: int
    series: list[Series]


@dataclass(frozen=True, slots=True)
class Simulation:
    start: datetime
    frames: list[Frame]
    ground_truth: dict[str, Any]


def simulate(
    params: SyntheticParams, index: int, progress: Callable[[float], None] = lambda _: None
) -> Simulation:
    """Simulate params.clusters[index]. The result depends only on params and index."""
    return _Simulator(params, index).run(progress)


class _Simulator:
    def __init__(self, params: SyntheticParams, index: int) -> None:
        assert params.end_at is not None  # noqa: S101  # set by validation
        self.p = params
        self.c: ClusterParams = params.clusters[index]
        self.start = params.end_at - timedelta(days=params.days)
        self.step = params.resolution_minutes * 60
        self.n = params.days * 86_400 // self.step
        self.days: Floats = np.arange(self.n) * self.step / 86_400

        # Independent streams: changing one part of the simulation leaves the others unchanged.
        # A new stream goes last: the children before it stay the same.
        seeds = np.random.SeedSequence([params.seed, index + 1]).spawn(8)
        streams = [np.random.default_rng(seed) for seed in seeds]
        self.rng_events, self.rng_demand, self.rng_usage = streams[:3]
        self.rng_nodes, self.rng_work, self.rng_gaps = streams[3:6]
        self.rng_created, self.rng_young = streams[6:8]
        # Active-active clusters see the same users, so part of their noise is shared.
        shared = np.random.default_rng(np.random.SeedSequence([params.seed, 0]))
        self.shared_noise = hourly_ar1(shared, self.days)

        weights = [cluster.traffic_weight for cluster in params.clusters]
        self.traffic = self.c.traffic_weight / (sum(weights) / len(weights))
        self.events = schedule(params, self.c.worker_nodes, self.rng_events)

    def time(self, day: float) -> str:
        return (self.start + timedelta(days=float(day))).replace(microsecond=0).isoformat()

    def run(self, progress: Callable[[float], None]) -> Simulation:
        c = self.c
        memory_per_node = c.memory_gib_per_node * GIB
        season = self._season()
        usage_factor, spikes = self._usage_factor()
        change = self._last_change()
        exists, ready, failures = self._workers()

        cpu, cpu_truth = self._demand(c.cpu_request, c.cpu_growth_per_day, change)
        memory, memory_truth = self._demand(
            c.memory_request_gib * GIB, c.memory_growth_gib_per_day * GIB, change
        )
        pods, pod_truth = self._demand(c.pods, c.pod_growth_per_day, change)

        workloads = build_workloads(
            self.p,
            c,
            self.rng_work,
            self.days,
            season,
            usage_factor * self.traffic,
            lambda done: progress(0.7 * done),
        )
        young = self._young_groups(workloads)

        def detailed(attribute: str) -> Floats:
            return sum((getattr(w, attribute) for w in workloads), np.zeros(self.n))

        # Background: what remains of the target after the workloads at their base size.
        def background(target: Floats, base: float) -> Floats:
            return np.asarray(np.maximum(target - base, 0.05 * target[0]))

        bg_cpu = background(cpu, sum(w.base_cpu_request for w in workloads))
        bg_memory = background(memory, sum(w.base_memory_request for w in workloads))
        bg_pods = np.round(background(pods, sum(w.base_replicas for w in workloads)))

        cpu_noise = 0.5 * self.shared_noise + np.sqrt(0.75) * hourly_ar1(self.rng_usage, self.days)
        memory_noise = 0.6 * cpu_noise + 0.8 * hourly_ar1(self.rng_usage, self.days)
        ratio = 1 / (1 + self.p.over_allocation_pct / 100)
        bg_cpu_usage = (
            bg_cpu * ratio * season * usage_factor * self.traffic * np.exp(self.p.noise * cpu_noise)
        )
        bg_memory_usage = (
            bg_memory
            * min(ratio * 1.3, 0.95)
            * (1 + 0.2 * (season - 1))
            * np.exp(0.4 * self.p.noise * memory_noise)
        )

        cpu_request = bg_cpu + detailed("total_cpu_request")
        memory_request = bg_memory + detailed("total_memory_request")
        pod_count = bg_pods + detailed("replicas")
        cpu_usage = bg_cpu_usage + detailed("total_cpu_usage")
        memory_usage = bg_memory_usage + detailed("total_memory_usage")

        # Nodes cannot use more than they have; everything slows down together.
        n_ready = ready.sum(axis=1).astype(np.float64)
        n_total = exists.sum(axis=1).astype(np.float64)
        cpu_scale = np.minimum(1, 0.98 * n_ready * c.cpu_per_node / cpu_usage)
        memory_scale = np.minimum(1, 0.98 * n_ready * memory_per_node / memory_usage)
        cpu_usage = cpu_usage * cpu_scale
        memory_usage = memory_usage * memory_scale

        scheduled = np.minimum.reduce(
            [
                np.ones(self.n),
                MAX_SCHEDULABLE * n_ready * c.cpu_per_node / cpu_request,
                MAX_SCHEDULABLE * n_ready * memory_per_node / memory_request,
                MAX_SCHEDULABLE * n_ready * c.max_pods_per_node / pod_count,
            ]
        )
        running = np.floor(pod_count * scheduled + 1e-9)
        namespaces = np.round(c.namespaces * pod_truth / c.pods)[change]

        cluster_values = {
            "cluster_cpu_allocatable": n_total * c.cpu_per_node,
            "cluster_cpu_request": cpu_request,
            "cluster_cpu_limit": 2 * bg_cpu + detailed("total_cpu_limit"),
            "cluster_cpu_usage": cpu_usage,
            "cluster_memory_allocatable": n_total * memory_per_node,
            "cluster_memory_request": memory_request,
            "cluster_memory_limit": 1.5 * bg_memory + detailed("total_memory_limit"),
            "cluster_memory_working_set": memory_usage,
            "cluster_pods_running": running,
            "cluster_pods_pending": pod_count - running,
            "cluster_pods_max": n_total * c.max_pods_per_node,
            "cluster_workers_ready": n_ready,
            "cluster_workers_total": n_total,
            # Synthetic clusters have worker nodes only.
            "cluster_nodes_ready": n_ready,
            "cluster_nodes_total": n_total,
            "cluster_namespaces": np.maximum(namespaces, 1),
        }
        # Computed before observations are removed below.
        truth = {
            "cpu": (cpu_truth, n_total * c.cpu_per_node),
            "memory": (memory_truth, n_total * memory_per_node),
            "pods": (pod_truth, n_total * c.max_pods_per_node),
        }
        cluster = [Series(name, {}, values) for name, values in cluster_values.items()]
        nodes = self._nodes(
            exists,
            ready,
            cpu_request=cpu_request * scheduled,
            memory_request=memory_request * scheduled,
            running=running,
            cpu_usage=cpu_usage,
            memory_usage=memory_usage,
        )
        stride = self.p.workload_resolution_minutes // self.p.resolution_minutes
        details = [
            Series(name, labels, values)
            for workload in workloads
            for name, labels, values in workload.series(stride, cpu_scale, memory_scale)
        ]
        details += self._created(sorted({workload.namespace for workload in workloads}), stride)
        self._before_creation(details, young, stride)
        gaps = self._remove_observations([*cluster, *nodes], details, stride)
        progress(1)

        frames = [
            Frame(MetricLevel.CLUSTER, self.step, cluster),
            Frame(MetricLevel.NODE, self.step, nodes),
            Frame(MetricLevel.WORKLOAD, self.step * stride, details),
        ]
        return Simulation(
            self.start,
            [frame for frame in frames if frame.series],
            self._ground_truth(truth, workloads, [*spikes, *failures, *gaps], young),
        )

    def _young_groups(self, workloads: list[Workload]) -> dict[str, YoungGroup]:
        """Application groups opened in the last weeks (ADR 017). Their namespaces are created
        then, and teams deploy days or weeks later: until then a workload has no replicas."""
        groups = sorted({group_of(workload.namespace) for workload in workloads})
        count = round(YOUNG_SHARE * len(groups))
        if self.p.days < YOUNG_MIN_DAYS or not count:
            return {}
        chosen = self.rng_young.choice(len(groups), size=count, replace=False).tolist()
        young = {}
        for index in sorted(chosen):
            opened = self.p.days - float(self.rng_young.uniform(*YOUNG_OPENED_DAYS_AGO))
            young[groups[index]] = YoungGroup(
                opened=opened,
                # One member a day or two after the other, as teams add environments.
                created={},
                deployed=opened + float(self.rng_young.uniform(*YOUNG_DEPLOY_AFTER_DAYS)),
            )
        for workload in workloads:
            group = young.get(group_of(workload.namespace))
            if group is None:
                continue
            if workload.namespace not in group.created:
                delay = 0.0 if not group.created else float(self.rng_young.uniform(0, 3))
                group.created[workload.namespace] = group.opened + delay
            begin = max(group.deployed, group.created[workload.namespace])
            workload.replicas[self.days < begin] = 0
        return young

    def _before_creation(
        self, details: list[Series], young: dict[str, YoungGroup], stride: int
    ) -> None:
        """Remove what a young namespace could not have had before it existed, as the collector
        does; its creation time is the real one."""
        created = {
            namespace: day for group in young.values() for namespace, day in group.created.items()
        }
        days = self.days[::stride]
        for series in details:
            day = created.get(series.labels.get("namespace", ""))
            if day is None:
                continue
            if series.metric == "namespace_created":
                series.values[:] = round(self.start.timestamp() + day * 86_400)
            series.values[days < day] = np.nan

    def _created(self, names: list[str], stride: int) -> list[Series]:
        """Creation times of the namespaces, up to two years before the simulation starts. The
        namespaces of young groups get theirs later, in _before_creation."""
        steps = self.n // stride
        return [
            Series(
                "namespace_created",
                {"namespace": name},
                np.full(steps, float(round(self.start.timestamp() - offset * 86_400))),
            )
            for name, offset in zip(
                names, self.rng_created.uniform(1, 730, len(names)).tolist(), strict=True
            )
        ]

    def _season(self) -> Floats:
        """Usage relative to its weekly mean: working hours in local time, quieter weekends."""
        zone = ZoneInfo(self.p.timezone)
        # Offset per hour, so daylight saving time is respected.
        offsets = np.array(
            [
                ((self.start + timedelta(hours=hour)).astimezone(zone).utcoffset() or timedelta())
                / timedelta(hours=1)
                for hour in range(self.p.days * 24)
            ]
        )
        since_monday = self.start.weekday() * 24 + self.start.hour + self.days * 24
        local = (since_monday + offsets[(self.days * 24 + 1e-9).astype(int)]) % 168

        def bump(hour: Floats) -> Floats:
            return np.exp(-0.5 * ((hour - 14) / 3.5) ** 2)

        mean = float(bump(np.linspace(0, 24, 1440, endpoint=False)).mean())
        daily = 1 + 1.4 * self.p.daily_seasonality * (bump(local % 24) - mean)
        weekly = np.where(local >= 120, 1 - self.p.weekly_seasonality, 1)
        # The floor keeps usage positive at full weekly seasonality.
        return np.maximum(daily * weekly / (1 - self.p.weekly_seasonality * 2 / 7), 0.02)

    def _usage_factor(self) -> tuple[Floats, list[dict[str, Any]]]:
        factor = np.ones(self.n)
        for event in self.events:
            factor[event.active(self.days)] *= event.usage
        anomalies = []
        for _ in range(int(self.rng_usage.poisson(self.p.peaks_per_month * self.p.days / 30))):
            begin = float(self.rng_usage.uniform(0, self.p.days - 0.2))
            end = begin + float(self.rng_usage.uniform(1, 4)) / 24
            size = float(self.rng_usage.uniform(1.2, 1.6))
            factor[(self.days >= begin) & (self.days < end)] *= size
            anomalies.append(
                {
                    "kind": "cpu_spike",
                    "start": self.time(begin),
                    "end": self.time(end),
                    "usage_multiplier": size,
                }
            )
        return factor, anomalies

    def _last_change(self) -> Indices:
        """For every step, the index of the latest deployment: requests are constant in between."""
        changes = np.zeros(self.n, dtype=bool)
        changes[0] = True
        count = int(self.rng_demand.poisson(4 * self.p.days))
        changes[(self.rng_demand.uniform(0, 1, count) * self.n).astype(int)] = True
        for event in self.events:
            for day in (event.start_day, event.end_day):
                if day is not None and (at := int(np.searchsorted(self.days, day))) < self.n:
                    changes[at] = True
        return np.maximum.accumulate(np.where(changes, np.arange(self.n), 0))

    def _demand(self, initial: float, growth: float, change: Indices) -> tuple[Floats, Floats]:
        """Return the observed target, and the underlying level without temporary effects."""
        rate = np.full(self.n, growth, dtype=np.float64)
        steps, pulses = np.zeros(self.n), np.zeros(self.n)
        for event in self.events:
            active = event.active(self.days)
            if event.impact == "ramp":
                rate[active] = growth * event.growth
            elif event.impact == "step":
                steps[active] += event.demand * initial
            elif event.impact == "pulse":
                pulses[active] += event.demand * initial
        grown = np.concatenate([[0.0], np.cumsum(rate[:-1])]) * self.step / 86_400
        underlying = initial + grown + steps
        jitter = 1 + 0.1 * self.p.noise * self.rng_demand.standard_normal(self.n)
        return ((underlying + pulses) * jitter)[change], underlying

    def _workers(self) -> tuple[Flags, Flags, list[dict[str, Any]]]:
        """Return which workers exist and which are Ready at every step, and the failures."""
        added = sum(event.nodes > 0 for event in self.events)
        exists = np.zeros((self.n, self.c.worker_nodes + added), dtype=bool)
        exists[:, : self.c.worker_nodes] = True
        present = list(range(self.c.worker_nodes))
        following = self.c.worker_nodes
        for event in self.events:
            active = event.active(self.days)
            if event.nodes > 0:
                exists[active, following] = True
                present.append(following)
                following += 1
            elif event.nodes < 0:
                exists[active, present.pop(0)] = False
        ready = exists.copy()
        failures = []
        for event in self.events:
            active = event.active(self.days)
            if event.kind != "node_failure" or not active.any():
                continue
            candidates = np.flatnonzero(ready[active].all(axis=0))
            if len(candidates) < 3:  # always keep two healthy nodes
                continue
            node = int(self.rng_nodes.choice(candidates))
            ready[active, node] = False
            failures.append(
                {
                    "kind": "node_failure",
                    "node": self._node_name(node),
                    "start": self.time(event.start_day),
                    "end": self.time(event.end_day or self.p.days),
                }
            )
        return exists, ready, failures

    def _node_name(self, index: int) -> str:
        return f"{self.c.cluster_id}-worker-{index + 1:02d}"

    def _nodes(
        self,
        exists: Flags,
        ready: Flags,
        *,
        cpu_request: Floats,
        memory_request: Floats,
        running: Floats,
        cpu_usage: Floats,
        memory_usage: Floats,
    ) -> list[Series]:
        """Split scheduled totals over Ready nodes. The shares add up to 1 at every step."""
        count = ready.sum(axis=1, keepdims=True)
        bias = np.where(ready, self.rng_nodes.uniform(-0.2, 0.2, ready.shape[1]), 0)
        bias = np.where(ready, bias - bias.sum(axis=1, keepdims=True) / count, 0)

        def split(total: Floats, per_node: float) -> Floats:
            # Imbalance shrinks as the cluster fills, so no node exceeds its capacity.
            utilization = total[:, None] / (count * per_node)
            share = np.where(ready, (1 + bias * (1 - utilization)) / count, 0)
            return np.asarray(share * total[:, None])

        cpu_per_node, pods_per_node = self.c.cpu_per_node, self.c.max_pods_per_node
        memory_per_node = self.c.memory_gib_per_node * GIB
        # Rounding the running total keeps the sum of whole pods equal to the cluster value.
        cumulative = np.floor(np.cumsum(split(running, pods_per_node), axis=1) + 0.5)
        present = np.where(exists, 1.0, np.nan)
        # A node that is down reports no usage. That is missing, not zero.
        observed = np.where(ready, 1.0, np.nan)
        values = {
            "node_cpu_allocatable": present * cpu_per_node,
            "node_cpu_request": present * split(cpu_request, cpu_per_node),
            "node_cpu_usage": observed * split(cpu_usage, cpu_per_node),
            "node_memory_allocatable": present * memory_per_node,
            "node_memory_request": present * split(memory_request, memory_per_node),
            "node_memory_usage": observed * split(memory_usage, memory_per_node),
            "node_pods": present * np.diff(cumulative, axis=1, prepend=0),
            "node_pods_max": present * pods_per_node,
            "node_ready": present * ready,
        }
        return [
            Series(
                name,
                {"node": self._node_name(node), "node_role": "worker"},
                matrix[:, node].copy(),
            )
            for node in range(exists.shape[1])
            for name, matrix in values.items()
        ]

    def _remove_observations(
        self, regular: list[Series], details: list[Series], stride: int
    ) -> list[dict[str, Any]]:
        """Remove half of missing_pct as outages of all metrics, and half at random."""
        share = self.p.missing_pct / 200
        if not share:
            return []
        outage = np.zeros(self.n, dtype=bool)
        gaps = []
        while outage.mean() < share:
            length = max(1, int(self.rng_gaps.uniform(1, 6) * 3600 / self.step))
            begin = int(self.rng_gaps.integers(0, self.n - length))
            outage[begin : begin + length] = True
            gaps.append(
                {
                    "kind": "monitoring_gap",
                    "start": self.time(self.days[begin]),
                    "end": self.time(self.days[begin] + length * self.step / 86_400),
                }
            )
        for series_list, mask in ((regular, outage), (details, outage[::stride])):
            for series in series_list:
                series.values[mask | (self.rng_gaps.random(len(mask)) < share)] = np.nan
        return gaps

    def _ground_truth(
        self,
        resources: dict[str, tuple[Floats, Floats]],
        workloads: list[Workload],
        anomalies: list[dict[str, Any]],
        young: dict[str, YoungGroup],
    ) -> dict[str, Any]:
        configured = {
            "cpu": self.c.cpu_growth_per_day,
            "memory": self.c.memory_growth_gib_per_day * GIB,
            "pods": self.c.pod_growth_per_day,
        }
        units = {"cpu": "cores", "memory": "bytes", "pods": "count"}
        ramps = [event.growth for event in self.events if event.impact == "ramp"]
        factor = ramps[-1] if ramps else 1.0
        return {
            "cluster_id": self.c.cluster_id,
            "history_start": self.start.isoformat(),
            "history_end": self.time(self.p.days),
            "resources": {
                name: {
                    "unit": units[name],
                    "baseline": float(level[0]),
                    "growth_per_day_configured": configured[name],
                    "growth_per_day_at_end": configured[name] * factor,
                    "level_at_end": float(level[-1]),
                    "capacity_at_end": float(capacity[-1]),
                    "threshold_crossings": {
                        str(threshold): self._crossing(
                            level, capacity * threshold / 100, configured[name] * factor
                        )
                        for threshold in THRESHOLDS
                    },
                }
                for name, (level, capacity) in resources.items()
            },
            "events": [describe(event, self.time) for event in self.events],
            "anomalies": [
                *anomalies,
                *(item for workload in workloads for item in workload.anomalies(self.time)),
            ],
            "workloads": [item for workload in workloads for item in workload.truth()],
            "young_groups": [
                {
                    "group": name,
                    "opened": self.time(group.opened),
                    "first_deployment": (
                        self.time(group.deployed) if group.deployed < self.p.days else None
                    ),
                }
                for name, group in young.items()
            ],
        }

    def _crossing(self, level: Floats, limit: Floats, growth: float) -> str | None:
        """First time the underlying demand reaches the limit; null if not within five years."""
        reached = np.flatnonzero(level >= limit)
        if len(reached):
            return self.time(self.days[reached[0]])
        if growth <= 0:
            return None
        remaining = float(limit[-1] - level[-1]) / growth
        if remaining > MAX_EXTRAPOLATION_DAYS:
            return None
        return self.time(self.days[-1] + remaining)
