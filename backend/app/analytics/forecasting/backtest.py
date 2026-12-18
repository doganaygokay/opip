"""Rolling-origin backtests: forecast from the past of a past moment, compare with what followed.

A forecast for origin T only receives measurements before T and events that had started by then
(events.known_at). Days are whole days counted from the start of the history.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

import numpy as np

from app.analytics.forecasting.events import Event, FloatArray, known_at
from app.analytics.forecasting.models import (
    LEVELS,
    MIN_INTERVAL_DAYS,
    WEEK_HOURS,
    Forecast,
    ForecastModel,
    InsufficientDataError,
    forecast,
)

HORIZONS = (1, 7, 14, 30, 60, 90)
TRAINING_WINDOWS = (14, 28, 60, 90, 180, 365)
MAX_ORIGINS = 24
# The first origin needs enough history for every model and its interval.
FIRST_ORIGIN = MIN_INTERVAL_DAYS
MIN_WINDOWS = 5
MIN_INDEPENDENT = 3
# A training window is compared only if it leaves this many test windows.
MIN_COMPARED = 3
# Past tests may widen an interval up to this factor. Beyond it, the model itself is wrong.
MAX_WIDENING = 5.0

BASELINES = (ForecastModel.NAIVE, ForecastModel.SEASONAL_NAIVE)
# Simplest first; decides between models with nearly equal errors.
CANDIDATES = (
    ForecastModel.EXPONENTIAL_SMOOTHING,
    ForecastModel.LINEAR,
    ForecastModel.HUBER,
    ForecastModel.THEIL_SEN,
)
REQUIRED_IMPROVEMENT = 0.10
REQUIRED_WINS = 0.60
NEARLY_EQUAL = 0.05
UNTESTED_MODEL = ForecastModel.HUBER


class Evidence(StrEnum):
    SUFFICIENT = "sufficient"
    LIMITED = "limited"  # too few windows, or windows that mostly overlap
    NONE = "none"


@dataclass(frozen=True)
class Window:
    """One forecast compared with the measurements that followed, over the whole horizon."""

    origin_day: int
    # Forecast minus measurement; NaN where nothing was measured.
    errors: FloatArray
    actual: FloatArray
    predicted: FloatArray
    # Interval level to whether each hour lies inside. None without an interval.
    inside: Mapping[int, FloatArray] | None
    # Interval level to the distance from the forecast, as a share of the distance of the bound.
    strain: Mapping[int, FloatArray] | None
    # Mean absolute error of seasonal naive inside the training data.
    scale: float

    @property
    def mae(self) -> float:
        return float(np.nanmean(np.abs(self.errors)))


@dataclass(frozen=True)
class Score:
    windows: int
    # How many of them fit next to each other without sharing measurements.
    independent: int
    observations: int
    mae: float
    rmse: float
    # Relative errors are None when they would divide by zero.
    mape: float | None
    wape: float | None
    mase: float | None
    bias: float
    coverage: Mapping[int, float | None]
    # Correlation of the errors of consecutive days.
    autocorrelation: float | None
    # Hourly errors at 5, 25, 50, 75 and 95 percent.
    quantiles: tuple[float, ...]

    @property
    def evidence(self) -> Evidence:
        return evidence(self.windows, self.independent)


def evidence(windows: int, independent: int) -> Evidence:
    if windows == 0:
        return Evidence.NONE
    enough = windows >= MIN_WINDOWS and independent >= MIN_INDEPENDENT
    return Evidence.SUFFICIENT if enough else Evidence.LIMITED


def origins(days: int) -> list[int]:
    """At most MAX_ORIGINS days, evenly spread, that do not all fall on the same weekday."""
    last = days - 1
    if last < FIRST_ORIGIN:
        return []
    stride = max(1, -(-(last - FIRST_ORIGIN) // (MAX_ORIGINS - 1)))
    if stride % 7 == 0:
        stride += 1
    return sorted(range(last, FIRST_ORIGIN - 1, -stride))


def evaluate(
    history: FloatArray,
    model: ForecastModel,
    horizons: Sequence[int],
    starts: Iterable[int],
    *,
    training_days: int | None = None,
    events: tuple[Event, ...] = (),
    intervals: bool = True,
) -> dict[int, list[Window]]:
    """Windows by horizon. One forecast per origin serves every horizon that still fits."""
    days = len(history) // 24
    result: dict[int, list[Window]] = {horizon: [] for horizon in horizons}
    for origin in starts:
        fitting = [horizon for horizon in horizons if origin + horizon <= days]
        if not fitting or (training_days and origin < training_days):
            continue
        first = origin - training_days if training_days else 0
        training = history[first * 24 : origin * 24]
        known = known_at(events, days - origin)
        try:
            made = forecast(training, model, max(fitting), known, intervals=intervals)
        except InsufficientDataError:
            continue
        scale = seasonal_scale(training)
        for horizon in fitting:
            size = horizon * 24
            actual = history[origin * 24 : origin * 24 + size]
            measured = np.isfinite(actual)
            if not measured.any():
                continue
            predicted = made.values[:size]
            inside = strain = None
            if made.interval_days >= horizon:
                inside = {
                    level: np.where(
                        measured,
                        (actual >= made.lower[level][:size]) & (actual <= made.upper[level][:size]),
                        np.nan,
                    )
                    for level in LEVELS
                }
                strain = {
                    level: _strain(
                        actual, predicted, made.lower[level][:size], made.upper[level][:size]
                    )
                    for level in LEVELS
                }
            result[horizon].append(
                Window(origin, predicted - actual, actual, predicted, inside, strain, scale)
            )
    return result


def _strain(
    actual: FloatArray, predicted: FloatArray, lower: FloatArray, upper: FloatArray
) -> FloatArray:
    above = actual >= predicted
    room = np.where(above, upper - predicted, predicted - lower)
    distance = np.abs(actual - predicted)
    # A bound on the forecast itself leaves no room at all.
    share = np.divide(distance, room, out=np.full(len(actual), np.inf), where=room > 0)
    result: FloatArray = np.where(distance == 0, 0, share)
    return result


def seasonal_scale(training: FloatArray) -> float:
    """What repeating the last week missed inside the training data; NaN if unknown."""
    changes = np.abs(training[WEEK_HOURS:] - training[:-WEEK_HOURS])
    return float(np.nanmean(changes)) if np.isfinite(changes).any() else float("nan")


def score(windows: Sequence[Window], days: int, horizon: int) -> Score | None:
    if not windows:
        return None
    errors = np.concatenate([window.errors for window in windows])
    actual = np.concatenate([window.actual for window in windows])
    measured = np.isfinite(errors)
    errors, actual = errors[measured], actual[measured]
    absolute = np.abs(errors)
    count = np.array([np.isfinite(window.errors).sum() for window in windows])
    scale = float((np.array([window.scale for window in windows]) * count).sum())
    coverage: dict[int, float | None] = {}
    for level in LEVELS:
        parts = [window.inside[level] for window in windows if window.inside]
        # The share of only some windows would not be comparable with the errors of all.
        complete = len(parts) == len(windows)
        coverage[level] = float(np.nanmean(np.concatenate(parts))) * 100 if complete else None
    return Score(
        windows=len(windows),
        independent=(days - min(window.origin_day for window in windows)) // horizon,
        observations=len(errors),
        mae=float(absolute.mean()),
        rmse=float(np.sqrt((errors**2).mean())),
        mape=None if (actual == 0).any() else float((absolute / np.abs(actual)).mean()) * 100,
        wape=float(absolute.sum() / np.abs(actual).sum()) * 100 if actual.any() else None,
        mase=float(absolute.sum() / scale) if scale > 0 else None,
        bias=float(errors.mean()),
        coverage=coverage,
        autocorrelation=_autocorrelation(windows),
        quantiles=tuple(float(value) for value in np.percentile(errors, [5, 25, 50, 75, 95])),
    )


def daily_means(hourly: FloatArray) -> FloatArray:
    """Mean of the measured hours of each day; NaN without any."""
    rows = hourly.reshape(-1, 24)
    known = np.isfinite(rows)
    count = known.sum(axis=1)
    total = np.where(known, rows, 0).sum(axis=1)
    result: FloatArray = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    return result


def _autocorrelation(windows: Sequence[Window]) -> float | None:
    """Of daily mean errors, over pairs of days inside the same window."""
    earlier, later = [], []
    for window in windows:
        daily = daily_means(window.errors)
        pairs = np.isfinite(daily[1:]) & np.isfinite(daily[:-1])
        earlier.append(daily[:-1][pairs])
        later.append(daily[1:][pairs])
    first, second = np.concatenate(earlier), np.concatenate(later)
    if len(first) < 10 or first.std() == 0 or second.std() == 0:
        return None
    return float(np.corrcoef(first, second)[0, 1])


def common(results: Mapping[ForecastModel, list[Window]]) -> dict[ForecastModel, list[Window]]:
    """Only origins at which every model with a result has one, so that errors are comparable."""
    present = {model: windows for model, windows in results.items() if windows}
    if not present:
        return {}
    shared = set.intersection(*({w.origin_day for w in windows} for windows in present.values()))
    return {
        model: [window for window in windows if window.origin_day in shared]
        for model, windows in present.items()
        if shared
    }


@dataclass(frozen=True)
class Selection:
    model: ForecastModel
    evidence: Evidence
    reason: str


def select(results: Mapping[ForecastModel, Sequence[Window]], days: int, horizon: int) -> Selection:
    """The rule of ADR 004, for windows with common origins."""
    tested = {model: windows for model, windows in results.items() if windows}
    baselines = [model for model in BASELINES if model in tested]
    if not baselines:
        return Selection(
            UNTESTED_MODEL,
            Evidence.NONE,
            f"The history is too short to test a forecast {_days(horizon)} ahead, so this is the "
            "default and not a tested choice.",
        )

    def mae(model: ForecastModel) -> float:
        errors = np.concatenate([window.errors for window in tested[model]])
        return float(np.nanmean(np.abs(errors)))

    baseline = min(baselines, key=mae)
    limit = mae(baseline)
    windows = len(tested[baseline])
    first = min(window.origin_day for window in tested[baseline])

    def wins(model: ForecastModel) -> float:
        pairs = zip(tested[model], tested[baseline], strict=True)
        return sum(own.mae < other.mae for own, other in pairs) / windows

    better = [
        model
        for model in CANDIDATES
        if model in tested
        and mae(model) <= (1 - REQUIRED_IMPROVEMENT) * limit
        and wins(model) >= REQUIRED_WINS
    ]
    tests = f"in {windows} {'test' if windows == 1 else 'tests'} {_days(horizon)} ahead"
    if better:
        # Errors of nearly zero differ by rounding only.
        close = (1 + NEARLY_EQUAL) * min(mae(model) for model in better) + 1e-6 * limit
        chosen = next(model for model in better if mae(model) <= close)
        reason = (
            f"Its average error was {round(100 * (1 - mae(chosen) / limit))}% lower than the "
            f"better baseline {tests}, and it was closer in {round(100 * wins(chosen))}% of them."
        )
    else:
        chosen = baseline
        reason = f"No other model was clearly better than this baseline {tests}."
    return Selection(chosen, evidence(windows, (days - first) // horizon), reason)


def _days(horizon: int) -> str:
    return "1 day" if horizon == 1 else f"{horizon} days"


def choose(history: FloatArray, horizon: int, events: tuple[Event, ...] = ()) -> Selection:
    """Pick a model for a forecast from this history, without using anything after it."""
    days = len(history) // 24
    starts = [origin for origin in origins(days) if origin + horizon <= days]
    results = {
        model: evaluate(history, model, [horizon], starts, events=events, intervals=False)[horizon]
        for model in (*BASELINES, *CANDIDATES)
    }
    return select(common(results), days, horizon)


@dataclass(frozen=True)
class IntervalTest:
    """How the interval of a forecast did on past data."""

    tests: int
    # Percent of the measurements inside the narrower interval.
    inside: float
    # Interval level to the factor that would have made it wide enough. At least 1.
    factors: Mapping[int, float]

    @property
    def widened(self) -> bool:
        return max(self.factors.values()) > 1


def check_interval(
    history: FloatArray, model: ForecastModel, horizon: int, events: tuple[Event, ...] = ()
) -> IntervalTest | None:
    """Test the interval on past data, like the models. None with fewer than MIN_COMPARED tests."""
    days = len(history) // 24
    starts = [origin for origin in origins(days) if origin + horizon <= days]
    windows = evaluate(history, model, [horizon], starts, events=events)[horizon]
    tested = [window for window in windows if window.inside and window.strain]
    if len(tested) < MIN_COMPARED:
        return None
    inside = np.concatenate([window.inside[min(LEVELS)] for window in tested if window.inside])
    factors = {}
    for level in LEVELS:
        strain = np.concatenate([window.strain[level] for window in tested if window.strain])
        strain = strain[np.isfinite(strain)]
        wanted = float(np.percentile(strain, level)) if len(strain) else 1.0
        factors[level] = min(max(wanted, 1.0), MAX_WIDENING)
    return IntervalTest(len(tested), float(np.nanmean(inside)) * 100, factors)


def widen(made: Forecast, factors: Mapping[int, float]) -> Forecast:
    """Move the bounds away from the forecast. A wider level never ends inside a narrower one."""
    lower, upper = dict(made.lower), dict(made.upper)
    below = above = np.zeros(len(made.values))
    for level in sorted(LEVELS):
        below = np.fmax(below, (made.values - made.lower[level]) * factors[level])
        above = np.fmax(above, (made.upper[level] - made.values) * factors[level])
        known = np.isfinite(made.lower[level])
        lower[level] = np.where(known, np.maximum(made.values - below, 0), np.nan)
        upper[level] = np.where(known, made.values + above, np.nan)
    return replace(made, lower=lower, upper=upper)


def usable_windows(days: int, horizon: int) -> list[int]:
    """Training windows that can be compared at common origins, shortest first."""
    starts = origins(days)
    return [
        length
        for length in TRAINING_WINDOWS
        if sum(length <= origin <= days - horizon for origin in starts) >= MIN_COMPARED
    ]
