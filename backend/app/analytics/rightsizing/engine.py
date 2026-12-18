"""Compares what a container requests with what it used, and recommends requests.

All values are per replica. Percentiles are of the busiest replica at each moment, because a request
applies to every replica and an average would hide an overloaded one. CPU and memory have separate
rules: too little CPU makes a container slow, too little memory gets it killed. The rules and their
initial thresholds are described in STATISTICAL_MODELS.md.
"""

import math
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

MIB = 1024**2

MIN_DAYS = 7  # less does not contain every weekday
CONFIDENT_DAYS = 14
RECENT_DAYS = 7
# A request is lowered only if the result is at least this much smaller.
MIN_CUT = 0.10
LARGE_CUT = 0.50
# Share of time a container was slowed down by its limit, on average and at its worst.
THROTTLED_MEAN = 0.05
THROTTLED_P95 = 0.25
CPU_LIMIT_STEP = 1.5
MEMORY_LIMIT_STEP = 1.25
# A lower memory limit keeps this many times the highest usage.
MEMORY_LIMIT_ROOM = 2.0
MIN_LIMIT_CUT = 0.20
# Standard deviation of daily averages, relative to their mean.
UNSTABLE = 0.6
RISING = 1.2
GROWTH_PER_MONTH = 0.10
LEAK_CORRELATION = 0.8
LEAK_RISE = 0.2
RESTARTS_PER_WEEK = 1.0
REPLICA_CHANGES_PER_WEEK = 2.0
PERCENTILES = (50, 75, 90, 95, 99)


class Decision(StrEnum):
    REDUCE = "reduce"
    INCREASE = "increase"
    KEEP = "keep"
    NONE = "none"  # the data does not support any recommendation


class Risk(StrEnum):
    """What can go wrong when the recommendation is applied."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Reason(StrEnum):
    BELOW_REQUEST = "below_request"
    ABOVE_REQUEST = "above_request"
    FITS = "fits"
    SMALL_MARGIN = "small_margin"
    NO_REQUEST = "no_request"
    THROTTLED = "throttled"
    OOM_KILLS = "oom_kills"
    LEAK = "leak"
    GROWING = "growing"
    UNSTABLE = "unstable"
    SHORT_HISTORY = "short_history"
    LOW_COVERAGE = "low_coverage"
    NOT_RUNNING = "not_running"
    NOT_MEASURED = "not_measured"


class Flag(StrEnum):
    THROTTLED = "throttled"
    AUTOSCALED = "autoscaled"
    CRITICAL = "critical"
    SHORT_PERIOD = "short_period"
    LARGE_CUT = "large_cut"
    PEAKS_ABOVE = "peaks_above"
    RISING = "rising"
    OOM_KILLS = "oom_kills"
    LEAK = "leak"
    GROWING = "growing"
    RESTARTS = "restarts"
    AVERAGE_ONLY = "average_only"


@dataclass(frozen=True)
class Policy:
    cpu_margin: float = 0.2
    memory_margin: float = 0.2
    min_coverage: float = 0.9


@dataclass(frozen=True)
class Container:
    """Measurements on one regular grid that ends with the period. NaN: not measured."""

    per_day: float
    cpu: FloatArray
    cpu_busiest: FloatArray
    throttled: FloatArray
    memory: FloatArray
    memory_busiest: FloatArray
    restarts: FloatArray
    oom_kills: FloatArray
    replicas: FloatArray
    # Newest configured values; None if there is none.
    cpu_request: float | None
    cpu_limit: float | None
    memory_request: float | None
    memory_limit: float | None
    critical: bool = False


@dataclass(frozen=True)
class Statistics:
    """Of the busiest replica, except the mean, which is over all replicas."""

    mean: float
    minimum: float
    p50: float
    p75: float
    p90: float
    p95: float
    p99: float
    maximum: float
    deviation: float
    # Highest value in the interval of a restart and the one after it.
    startup: float | None


@dataclass
class Result:
    decision: Decision
    reason: Reason
    recommended: float | None = None
    # None: leave the limit as it is.
    recommended_limit: float | None = None
    risk: Risk | None = None
    flags: list[Flag] = field(default_factory=list)
    statistics: Statistics | None = None


@dataclass(frozen=True)
class Analysis:
    cpu: Result
    memory: Result
    # Days from the first measurement to the end of the period.
    days: float
    # Share of those days that was measured, of the worse of CPU and memory.
    coverage: float
    replicas: float
    autoscaled: bool
    restarts: int
    oom_kills: int
    throttled_mean: float | None
    throttled_p95: float | None


def round_cpu(cores: float) -> float:
    """Up to 10 millicores, or 50 from one core on."""
    step = 10 if cores < 1 else 50
    return max(math.ceil(cores * 1000 / step - 1e-6) * step, 10) / 1000


def round_memory(size: float) -> float:
    """Up to 1 MiB, or 16 MiB from 256 MiB on."""
    step = 1 if size < 256 * MIB else 16
    return float(max(math.ceil(size / MIB / step - 1e-6) * step, 1) * MIB)


def analyse(container: Container, policy: Policy) -> Analysis:
    days, coverage, problem = _evidence(container, policy)
    weeks = max(days / 7, 1e-9)
    restarts = int(np.nansum(container.restarts))
    oom_kills = int(np.nansum(container.oom_kills))
    replicas = container.replicas[np.isfinite(container.replicas)]
    autoscaled = bool(
        len(replicas) > 1 and np.count_nonzero(np.diff(replicas)) / weeks > REPLICA_CHANGES_PER_WEEK
    )
    throttled = container.throttled[np.isfinite(container.throttled)]
    throttled_mean = float(throttled.mean()) if len(throttled) else None
    throttled_p95 = float(np.percentile(throttled, 95)) if len(throttled) else None

    common = [Flag.CRITICAL] if container.critical else []
    if days < CONFIDENT_DAYS:
        common.append(Flag.SHORT_PERIOD)

    cpu_values, cpu_average_only = _busiest(container.cpu_busiest, container.cpu)
    memory_values, memory_average_only = _busiest(container.memory_busiest, container.memory)
    slowed = (throttled_mean or 0) >= THROTTLED_MEAN or (throttled_p95 or 0) >= THROTTLED_P95
    cpu_flags = [
        *common,
        *([Flag.THROTTLED] if slowed else []),
        *([Flag.AUTOSCALED] if autoscaled else []),
        *([Flag.AVERAGE_ONLY] if cpu_average_only else []),
    ]
    cpu = _cpu(container, cpu_values, policy, cpu_flags, problem)

    memory_flags = [
        *common,
        *([Flag.OOM_KILLS] if oom_kills else []),
        *([Flag.RESTARTS] if (restarts - oom_kills) / weeks > RESTARTS_PER_WEEK else []),
        *([Flag.AVERAGE_ONLY] if memory_average_only else []),
    ]
    memory = _memory(container, memory_values, policy, memory_flags, problem)
    return Analysis(
        cpu=cpu,
        memory=memory,
        days=days,
        coverage=coverage,
        replicas=float(replicas.mean()) if len(replicas) else 1.0,
        autoscaled=autoscaled,
        restarts=restarts,
        oom_kills=oom_kills,
        throttled_mean=throttled_mean,
        throttled_p95=throttled_p95,
    )


def _busiest(busiest: FloatArray, average: FloatArray) -> tuple[FloatArray, bool]:
    if np.isfinite(busiest).any():
        return busiest, False
    return average, True


def _evidence(container: Container, policy: Policy) -> tuple[float, float, Reason | None]:
    """Days and coverage since the container was first seen, and why that is not enough."""
    measured = [np.isfinite(container.cpu), np.isfinite(container.memory)]
    seen = measured[0] | measured[1]
    if not seen.any():
        return 0.0, 0.0, Reason.NOT_MEASURED
    first = int(np.argmax(seen))
    silent = int(np.argmax(seen[::-1]))
    steps = len(seen) - first
    days = steps / container.per_day
    coverage = float(min(part[first:].mean() for part in measured))
    if silent > container.per_day:
        return days, coverage, Reason.NOT_RUNNING
    if days < MIN_DAYS:
        return days, coverage, Reason.SHORT_HISTORY
    if coverage < policy.min_coverage:
        return days, coverage, Reason.LOW_COVERAGE
    return days, coverage, None


def describe(values: FloatArray, average: FloatArray, restarts: FloatArray) -> Statistics | None:
    known = values[np.isfinite(values)]
    if not len(known):
        return None
    middle = [float(value) for value in np.percentile(known, PERCENTILES)]
    starting = np.nan_to_num(restarts) > 0
    starting[1:] |= starting[:-1].copy()
    startup = values[starting & np.isfinite(values)]
    means = average[np.isfinite(average)]
    return Statistics(
        mean=float((means if len(means) else known).mean()),
        minimum=float(known.min()),
        p50=middle[0],
        p75=middle[1],
        p90=middle[2],
        p95=middle[3],
        p99=middle[4],
        maximum=float(known.max()),
        deviation=float(known.std()),
        startup=float(startup.max()) if len(startup) else None,
    )


def _daily(values: FloatArray, per_day: float, *, highest: bool = False) -> FloatArray:
    """One value per whole day, counted back from the end. Days without any are left out."""
    size = round(per_day)
    rows = values[len(values) % size :].reshape(-1, size)
    rows = rows[np.isfinite(rows).any(axis=1)]
    result: FloatArray = np.nanmax(rows, axis=1) if highest else np.nanmean(rows, axis=1)
    return result


def _percentile(values: FloatArray, percent: int, per_day: float) -> tuple[float, bool]:
    """Of the whole period or of the last week, whichever is higher, and whether use is rising."""
    whole = float(np.nanpercentile(values, percent))
    split = len(values) - round(RECENT_DAYS * per_day)
    last, before = values[max(split, 0) :], values[: max(split, 0)]
    if not np.isfinite(last).any():
        return whole, False
    recent = float(np.nanpercentile(last, percent))
    rising = np.isfinite(before).any() and recent > RISING * np.nanpercentile(before, percent)
    return max(whole, recent), bool(rising)


def _cpu(
    container: Container,
    values: FloatArray,
    policy: Policy,
    flags: list[Flag],
    problem: Reason | None,
) -> Result:
    statistics = describe(values, container.cpu, container.restarts)
    request, limit = container.cpu_request, container.cpu_limit
    if statistics is None or problem:
        return Result(
            Decision.NONE, problem or Reason.NOT_MEASURED, flags=flags, statistics=statistics
        )
    need, rising = _percentile(values, 99 if container.critical else 95, container.per_day)
    if rising:
        flags.append(Flag.RISING)
    target = round_cpu(need * (1 + policy.cpu_margin))
    throttled = Flag.THROTTLED in flags
    daily = _daily(container.cpu, container.per_day)
    unstable = len(daily) > 0 and daily.mean() > 0 and daily.std() / daily.mean() > UNSTABLE

    result = Result(Decision.KEEP, Reason.FITS, request, flags=flags, statistics=statistics)
    if request is None:
        result = Result(Decision.INCREASE, Reason.NO_REQUEST, target)
    elif need > request:
        result = Result(Decision.INCREASE, Reason.ABOVE_REQUEST, target)
    elif target > (1 - MIN_CUT) * request:
        result.reason = Reason.SMALL_MARGIN if target > request else Reason.FITS
    elif throttled:
        # The limit holds usage down, so low percentiles prove nothing.
        result.reason = Reason.THROTTLED
    elif unstable:
        result = Result(Decision.NONE, Reason.UNSTABLE)
    else:
        result = Result(Decision.REDUCE, Reason.BELOW_REQUEST, target)
    result.flags, result.statistics = flags, statistics

    if limit:
        if throttled:
            result.recommended_limit = round_cpu(
                max(limit * CPU_LIMIT_STEP, result.recommended or 0)
            )
        elif result.recommended and result.recommended > limit:
            # A request cannot exceed the limit; keep their ratio.
            result.recommended_limit = round_cpu(
                result.recommended * max(limit / request, 1) if request else result.recommended
            )
    if result.decision is Decision.REDUCE and request and result.recommended:
        _warn_about_cut(result, request, statistics)
        result.risk = _risk(flags, high=(Flag.AUTOSCALED,))
    elif result.decision is Decision.INCREASE:
        result.risk = Risk.MEDIUM if throttled else Risk.LOW
    return result


def _memory(
    container: Container,
    values: FloatArray,
    policy: Policy,
    flags: list[Flag],
    problem: Reason | None,
) -> Result:
    statistics = describe(values, container.memory, container.restarts)
    request, limit = container.memory_request, container.memory_limit
    if statistics is None or problem:
        return Result(
            Decision.NONE, problem or Reason.NOT_MEASURED, flags=flags, statistics=statistics
        )
    need = statistics.maximum
    target = round_memory(need * (1 + policy.memory_margin))
    killed = Flag.OOM_KILLS in flags
    leaking = _leaks(container)
    growing = not leaking and _grows(container)
    if leaking:
        flags.append(Flag.LEAK)
    if growing:
        flags.append(Flag.GROWING)

    result = Result(Decision.KEEP, Reason.FITS, request)
    if leaking:
        # More memory only delays the next restart.
        result = Result(Decision.NONE, Reason.LEAK)
    elif request is None:
        result = Result(Decision.INCREASE, Reason.NO_REQUEST, target)
    elif killed:
        result = (
            Result(Decision.INCREASE, Reason.OOM_KILLS, target)
            if target > request
            else Result(Decision.KEEP, Reason.OOM_KILLS, request)
        )
    elif need > request:
        result = Result(Decision.INCREASE, Reason.ABOVE_REQUEST, target)
    elif target > (1 - MIN_CUT) * request:
        result.reason = Reason.SMALL_MARGIN if target > request else Reason.FITS
    elif growing:
        result.reason = Reason.GROWING
    else:
        result = Result(Decision.REDUCE, Reason.BELOW_REQUEST, target)
    result.flags, result.statistics = flags, statistics

    if limit and result.decision is not Decision.NONE:
        recommended = result.recommended or 0
        room = round_memory(need * MEMORY_LIMIT_ROOM)
        if killed:
            result.recommended_limit = round_memory(max(limit * MEMORY_LIMIT_STEP, recommended))
        elif recommended > limit:
            result.recommended_limit = round_memory(
                recommended * max(limit / request, 1) if request else recommended
            )
        elif (
            result.decision is not Decision.INCREASE
            and not growing
            and Flag.SHORT_PERIOD not in flags
            and max(room, recommended) <= (1 - MIN_LIMIT_CUT) * limit
        ):
            result.recommended_limit = max(room, recommended)
    if result.decision is Decision.REDUCE and request and result.recommended:
        _warn_about_cut(result, request, statistics)
        result.risk = _risk(flags)
    elif result.decision is Decision.INCREASE:
        # The highest usage of a killed container is unknown.
        result.risk = Risk.HIGH if killed else Risk.LOW
    return result


def _warn_about_cut(result: Result, request: float, statistics: Statistics) -> None:
    recommended = result.recommended or 0
    if recommended < (1 - LARGE_CUT) * request:
        result.flags.append(Flag.LARGE_CUT)
    if statistics.p99 > recommended:
        result.flags.append(Flag.PEAKS_ABOVE)


def _risk(flags: list[Flag], high: tuple[Flag, ...] = ()) -> Risk:
    if any(flag in flags for flag in high):
        return Risk.HIGH
    return Risk.MEDIUM if flags else Risk.LOW


def _grows(container: Container) -> bool:
    """Daily highest values that rise steadily, by more than a share of their level per month."""
    daily = _daily(container.memory, container.per_day, highest=True)
    if len(daily) < MIN_DAYS:
        return False
    first, second = np.triu_indices(len(daily), 1)
    slopes = (daily[second] - daily[first]) / (second - first)
    monthly = 30 * float(np.median(slopes))
    return bool(monthly > GROWTH_PER_MONTH * np.median(daily) and (slopes > 0).mean() > 0.75)


def _leaks(container: Container) -> bool:
    """Memory that climbs between restarts and falls with each of them."""
    boundaries = np.flatnonzero(
        (np.nan_to_num(container.restarts) > 0) | (np.nan_to_num(container.oom_kills) > 0)
    )
    if not len(boundaries):
        return False
    level = float(np.nanmedian(container.memory))
    times, sizes, rises = [], [], []
    for part in np.split(np.arange(len(container.memory)), boundaries):
        part = part[np.isfinite(container.memory[part])]
        # The interval of the restart itself mixes both lives of the container.
        part = part[1:]
        if len(part) < container.per_day:
            continue
        memory = container.memory[part]
        edge = max(len(part) // 10, 1)
        rises.append(float(memory[-edge:].mean() - memory[:edge].mean()))
        times.append(part - part.mean())
        sizes.append(memory - memory.mean())
    if len(rises) < 2 or np.median(rises) < LEAK_RISE * level:
        return False
    time, size = np.concatenate(times), np.concatenate(sizes)
    return bool(size.std() > 0 and np.corrcoef(time, size)[0, 1] > LEAK_CORRELATION)
