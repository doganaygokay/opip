"""Forecast models for hourly series. Plain arrays in and out; no database, no HTTP.

Time is measured from the origin, the end of the training data: hour k covers the hour that starts k
hours after it, so training hours are negative. A day is 24 hours counted back from the origin, and
hour k belongs to position k mod 168 of the weekly pattern. STATISTICAL_MODELS.md has the formulas.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from app.analytics import averages
from app.analytics.forecasting.events import (
    Effect,
    Event,
    FloatArray,
    IntArray,
    ShapeKind,
)

WEEK_DAYS = 7
WEEK_HOURS = 168
# A day needs this many measured hours to count.
MIN_DAY_HOURS = 12
# Eight parameters are fitted: the slope and one effect per weekday.
MIN_TREND_DAYS = 10
MIN_TREND_SPAN_DAYS = 14
MIN_INTERVAL_DAYS = 21
# Days beyond the number of parameters.
MIN_SPARE_DAYS = 2
REPLICATES = 400
HUBER_K = 1.345
# Measured days an event needs, both with and without its effect, before the effect is estimated.
MIN_EVENT_DAYS = {ShapeKind.PULSE: 1, ShapeKind.STEP: 3, ShapeKind.RAMP: 7}
SMOOTHING = np.linspace(0.05, 1, 20)
LEVELS = (80, 95)


class ForecastModel(StrEnum):
    NAIVE = "naive"
    SEASONAL_NAIVE = "seasonal_naive"
    EXPONENTIAL_SMOOTHING = "exponential_smoothing"
    LINEAR = "linear"
    HUBER = "huber"
    THEIL_SEN = "theil_sen"

    @property
    def has_trend(self) -> bool:
        return self in (ForecastModel.LINEAR, ForecastModel.HUBER, ForecastModel.THEIL_SEN)

    @property
    def min_days(self) -> int:
        if self is ForecastModel.NAIVE:
            return 1
        return WEEK_DAYS if self is ForecastModel.SEASONAL_NAIVE else MIN_TREND_SPAN_DAYS


class InsufficientDataError(Exception):
    """The history cannot support the model. The message is shown to the user."""


@dataclass(frozen=True)
class Fit:
    """Level at the origin, growth per day, deviations by hour of the week, and events."""

    # Without the effects of events.
    level: float
    slope: float
    pattern: FloatArray
    effects: tuple[Effect, ...] = ()

    def trend(self, hours: IntArray) -> FloatArray:
        result: FloatArray = self.level + self.slope * (hours + 0.5) / 24
        for effect in self.effects:
            result = result + effect.at(hours)
        return result

    def values(self, hours: IntArray) -> FloatArray:
        # Demand cannot be negative, however long it has been falling.
        return np.maximum(self.trend(hours) + self.pattern[hours % WEEK_HOURS], 0)

    @property
    def present_level(self) -> float:
        """Level at the origin with the events that are in effect."""
        return self.level + sum(float(effect.at(np.array([-1]))[0]) for effect in self.effects)

    def present_peak(self) -> float:
        """The highest hour of a week at today's level."""
        return self.present_level + float(self.pattern.max())

    @property
    def growth(self) -> float:
        """Growth per day at the origin, including changes of growth that already happened."""
        return self.slope + sum(e.amount for e in self.effects if _changes_growth(e.event))

    @property
    def has_planned_events(self) -> bool:
        """Whether an event changes the future in another way than growth does."""
        return any(
            effect.event.shape.start >= 0
            or effect.event.shape.end is not None
            or effect.event.shape.repeat_days is not None
            for effect in self.effects
        )


def _changes_growth(event: Event) -> bool:
    shape = event.shape
    return shape.kind is ShapeKind.RAMP and shape.start < 0 and (shape.end is None or shape.end > 0)


@dataclass(frozen=True)
class Forecast:
    fit: Fit
    values: FloatArray
    # Interval level in percent to its bounds. NaN where the history supports no interval.
    lower: dict[int, FloatArray]
    upper: dict[int, FloatArray]
    # Bounds of the 95% interval of the growth, if there is one.
    slope_interval: tuple[float, float] | None
    # Why events were not used. Shown to the user.
    notes: tuple[str, ...] = ()

    @property
    def interval_days(self) -> int:
        """Days from the origin that have an interval."""
        return int(np.isfinite(self.upper[LEVELS[0]]).sum()) // 24


def forecast(
    history: FloatArray,
    model: ForecastModel,
    horizon_days: int,
    events: Sequence[Event] = (),
    *,
    intervals: bool = True,
) -> Forecast:
    """Forecast from hourly averages up to the origin. NaN means not measured."""
    days = len(history) // 24
    if days < model.min_days:
        raise InsufficientDataError(
            f"This model needs at least {model.min_days} days of history; there are {days}"
        )
    hourly = history[len(history) - days * 24 :].reshape(days, 24)
    if not np.isfinite(hourly[-1]).any():
        raise InsufficientDataError("There are no measurements in the last 24 hours")
    if model.has_trend:
        return _trend_forecast(hourly, model, horizon_days, events, intervals)

    ahead = np.arange(horizon_days * 24)
    planned, notes = _planned(events, ahead)
    if model is ForecastModel.EXPONENTIAL_SMOOTHING:
        fit, errors = _smoothing(hourly)
    else:
        fit, errors = _naive(hourly, model)
    fit = replace(fit, effects=planned)
    values = fit.values(ahead)
    lower, upper = _past_error_interval(values, errors if intervals else None)
    return Forecast(fit, values, lower, upper, None, notes)


# The errors a model would have made at this number of days ahead, one row per past origin.
PastErrors = Callable[[int], FloatArray]


def _planned(
    events: Sequence[Event], ahead: IntArray
) -> tuple[tuple[Effect, ...], tuple[str, ...]]:
    """Events after the origin, for models that cannot estimate past ones."""
    effects, notes = [], []
    for event in events:
        if event.shape.start < 0:
            notes.append(
                f"{event.name}: this model does not separate past events from the measurements."
            )
        elif event.shape.at(ahead).any():
            if event.amount is None:
                notes.append(_unknown(event))
            else:
                effects.append(Effect(event, event.amount, estimated=False))
    return tuple(effects), tuple(notes)


def _unknown(event: Event) -> str:
    return f"{event.name}: no expected change is stated for this metric, so it is left out."


def _empty_interval(size: int) -> dict[int, FloatArray]:
    return {level: np.full(size, np.nan) for level in LEVELS}


def _past_error_interval(
    values: FloatArray, past_errors: PastErrors | None
) -> tuple[dict[int, FloatArray], dict[int, FloatArray]]:
    lower, upper = _empty_interval(len(values)), _empty_interval(len(values))
    for lead in range(1, len(values) // 24 + 1 if past_errors else 1):
        errors = past_errors(lead) if past_errors else np.empty((0, 24))
        measured = np.isfinite(errors)
        if measured.any(axis=1).sum() < MIN_INTERVAL_DAYS:
            break
        hours = slice((lead - 1) * 24, lead * 24)
        for level in LEVELS:
            low, high = np.percentile(errors[measured], [(100 - level) / 2, (100 + level) / 2])
            lower[level][hours] = np.maximum(values[hours] + low, 0)
            upper[level][hours] = np.maximum(values[hours] + high, 0)
    return lower, upper


def _naive(hourly: FloatArray, model: ForecastModel) -> tuple[Fit, PastErrors]:
    days = len(hourly)
    if model is ForecastModel.NAIVE:
        filled = hourly.ravel()
        last = float(filled[np.isfinite(filled)][-1])
        return Fit(
            last, 0.0, np.zeros(WEEK_HOURS)
        ), lambda lead: hourly[lead:] - hourly[: max(days - lead, 0), 23:24]

    week = hourly[-WEEK_DAYS:].copy()
    # A missing hour is taken from the week before, and so on.
    for back in range(1, days // WEEK_DAYS):
        end = days - back * WEEK_DAYS
        week = np.where(np.isfinite(week), week, hourly[end - WEEK_DAYS : end])
    week = _fill(week)
    level = float(week.mean())

    def past_errors(lead: int) -> FloatArray:
        # The same weekday in the last week before the origin.
        back = WEEK_DAYS * -(-lead // WEEK_DAYS)
        return hourly[back:] - hourly[: max(days - back, 0)]

    return Fit(level, 0.0, week.ravel() - level), past_errors


def _smoothing(hourly: FloatArray) -> tuple[Fit, PastErrors]:
    """Simple exponential smoothing of daily levels, plus the weekly pattern.

    The weight of new days is the one that would have predicted the next day best.
    """
    days = len(hourly)
    daily, valid, weekday, centre = _usable_days(hourly)
    beta = _estimator(ForecastModel.LINEAR, centre, weekday, np.empty((len(centre), 0)))(
        daily[valid][None]
    )[0]
    hours = np.arange(-days * 24, 0)
    pattern = _pattern(hourly - (beta[0] * (hours + 0.5) / 24).reshape(days, 24), averages.mean)
    pattern = pattern - pattern.mean()
    by_weekday = pattern.mean(axis=1)
    level_of_day = daily - by_weekday[np.arange(-days, 0) % WEEK_DAYS]

    first = int(np.flatnonzero(valid)[0])
    level = np.full(len(SMOOTHING), level_of_day[first])
    levels = np.full((len(SMOOTHING), days), np.nan)
    squared = np.zeros(len(SMOOTHING))
    for day in range(first, days):
        if valid[day]:
            error = level_of_day[day] - level
            squared += error**2
            level = level + SMOOTHING * error
        levels[:, day] = level
    best = levels[int(squared.argmin())]
    fit = Fit(float(best[-1]), 0.0, pattern.ravel())

    def past_errors(lead: int) -> FloatArray:
        target = pattern[np.arange(-days + lead, 0) % WEEK_DAYS]
        errors: FloatArray = hourly[lead:] - best[: max(days - lead, 0), None] - target
        return errors

    return fit, past_errors


def _usable_days(hourly: FloatArray) -> tuple[FloatArray, NDArray[np.bool_], IntArray, FloatArray]:
    """Daily means, which of them count, and weekday and centre of those."""
    days = len(hourly)
    position = np.arange(-days, 0)
    weekday = position % WEEK_DAYS
    daily = _daily_means(hourly)
    valid = np.isfinite(daily)
    if valid.sum() < MIN_TREND_DAYS or len(np.unique(weekday[valid])) < WEEK_DAYS:
        raise InsufficientDataError(
            f"This model needs {MIN_TREND_DAYS} days with enough measurements, and every weekday; "
            f"there are {int(valid.sum())} such days"
        )
    return daily, valid, weekday[valid], position[valid].astype(np.float64) + 0.5


def _pattern(detrended: FloatArray, middle: Callable[[FloatArray, int], FloatArray]) -> FloatArray:
    """Typical value of every hour of the week; rows are weekdays."""
    days = len(detrended)
    pattern = np.full((WEEK_DAYS, 24), np.nan)
    for day in range(WEEK_DAYS):
        own = detrended[np.arange(-days, 0) % WEEK_DAYS == day]
        if len(own):
            pattern[day] = middle(own, 0)
    return _fill(pattern)


def _trend_forecast(
    hourly: FloatArray,
    model: ForecastModel,
    horizon_days: int,
    events: Sequence[Event],
    intervals: bool,
) -> Forecast:
    days = len(hourly)
    hours, ahead = np.arange(-days * 24, 0), np.arange(horizon_days * 24)
    _, valid, weekday, centre = _usable_days(hourly)
    estimated, stated, notes = _assign(events, hourly, valid, _design(centre, weekday), ahead)
    for effect in stated:
        hourly = hourly - effect.at(hours).reshape(days, 24)
    daily = _daily_means(hourly)[valid]
    columns = np.column_stack(
        [np.empty((len(centre), 0)), *(_daily_shape(event, hourly, valid) for event in estimated)]
    )
    estimate = _estimator(model, centre, weekday, columns)
    beta = estimate(daily[None])[0]
    slope, amounts = float(beta[0]), beta[1 + WEEK_DAYS :]
    effects = [
        Effect(event, float(amount), estimated=True)
        for event, amount in zip(estimated, amounts, strict=True)
    ]

    explained = slope * (hours + 0.5) / 24 + sum(effect.at(hours) for effect in effects)
    pattern = _pattern(
        hourly - explained.reshape(days, 24),
        averages.mean if model is ForecastModel.LINEAR else averages.median,
    )
    level = float(pattern.mean())
    own = Fit(level, slope, pattern.ravel() - level, tuple(effects))
    fit = replace(own, effects=(*effects, *stated))
    values = fit.values(ahead)
    if not intervals or len(daily) < max(MIN_INTERVAL_DAYS, len(beta) + MIN_SPARE_DAYS):
        size = len(ahead)
        return Forecast(fit, values, _empty_interval(size), _empty_interval(size), None, notes)

    residuals = (hourly.ravel() - own.trend(hours) - own.pattern[hours % WEEK_HOURS]).reshape(
        days, 24
    )[valid]
    base = fit.trend(ahead) + fit.pattern[ahead % WEEK_HOURS]
    future = np.column_stack(
        [
            _design((ahead + 0.5) / 24, (ahead // 24) % WEEK_DAYS),
            *(event.shape.at(ahead) for event in estimated),
        ]
    )
    paths, changes = _bootstrap(residuals, estimate, daily, base, future)
    lower, upper = {}, {}
    shares = [(100 + sign * share) / 2 for share in LEVELS for sign in (-1, 1)]
    bounds = np.maximum(np.percentile(paths, shares, axis=0), 0)
    for index, share in enumerate(LEVELS):
        lower[share], upper[share] = bounds[2 * index], bounds[2 * index + 1]

    ramps = [1 + WEEK_DAYS + i for i, event in enumerate(estimated) if _changes_growth(event)]
    low, high = fit.growth + np.percentile(changes[:, [0, *ramps]].sum(axis=1), [2.5, 97.5])
    with_bounds = []
    for index, effect in enumerate(effects):
        bounds = effect.amount + np.percentile(changes[:, 1 + WEEK_DAYS + index], [2.5, 97.5])
        with_bounds.append(replace(effect, low=float(bounds[0]), high=float(bounds[1])))
    fit = replace(fit, effects=(*with_bounds, *stated))
    return Forecast(fit, values, lower, upper, (float(low), float(high)), notes)


def _daily_shape(event: Event, hourly: FloatArray, valid: NDArray[np.bool_]) -> FloatArray:
    """Average of the shape over the measured hours of every usable day."""
    measured = np.isfinite(hourly)
    shape = event.shape.at(np.arange(-hourly.size, 0)).reshape(hourly.shape)
    result: FloatArray = (shape * measured).sum(axis=1)[valid] / measured.sum(axis=1)[valid]
    return result


def _assign(
    events: Sequence[Event],
    hourly: FloatArray,
    valid: NDArray[np.bool_],
    design: FloatArray,
    ahead: IntArray,
) -> tuple[list[Event], list[Effect], tuple[str, ...]]:
    """Decide for every event how it enters the model.

    An event in the history is estimated from it, whatever was stated. If that is impossible, the
    stated amount is taken out of the history and added again from the start of the event on. An
    event after the origin only has the second part. Nothing is counted twice.
    """
    estimated: list[Event] = []
    stated: list[Effect] = []
    notes: list[str] = []
    for event in events:
        shape = event.shape
        column = _daily_shape(event, hourly, valid)
        if not column.any() and not shape.at(ahead).any():
            continue  # over before the history starts, or after the horizon
        if column.any():
            constant = np.ptp(column) == 0
            old_ramp = (
                shape.kind is ShapeKind.RAMP
                and shape.start <= -len(hourly)
                and (shape.end is None or shape.end >= 0)
            )
            if (constant and shape.kind is not ShapeKind.PULSE) or old_ramp:
                continue  # in effect all the time, so it is part of the level or the growth
            wider = np.column_stack([design, column])
            needed = MIN_EVENT_DAYS[shape.kind]
            if (
                min((column > 0).sum(), (column == 0).sum()) >= needed
                and len(wider) - wider.shape[1] >= MIN_SPARE_DAYS
                and _independent(wider)
            ):
                design = wider
                estimated.append(event)
                continue
        if event.amount is not None:
            stated.append(Effect(event, event.amount, estimated=False))
        elif column.any():
            notes.append(
                f"{event.name}: its effect cannot be told apart from growth and the weekly pattern "
                "with this history, so the measurements are used as they are."
            )
        else:
            notes.append(_unknown(event))
    return estimated, stated, tuple(notes)


def _independent(design: FloatArray) -> bool:
    scaled = design / np.linalg.norm(design, axis=0)
    return bool(np.linalg.cond(scaled) < 1e3)


def _daily_means(hourly: FloatArray) -> FloatArray:
    """Mean of every day; a missing hour does not shift it by its place in the daily cycle."""
    measured = np.isfinite(hourly)
    complete = hourly[measured.all(axis=1)]
    cycle = (
        (complete - complete.mean(axis=1, keepdims=True)).mean(axis=0)
        if len(complete)
        else np.zeros(24)
    )
    total = np.where(measured, hourly - cycle, 0).sum(axis=1)
    count = measured.sum(axis=1)
    return np.where(count >= MIN_DAY_HOURS, total / np.maximum(count, 1), np.nan)


def _fill(week: FloatArray) -> FloatArray:
    """Hours of the week without any measurement get the average of that hour on other days."""
    if np.isfinite(week).all():
        return week
    measured = np.isfinite(week)
    count = measured.sum(axis=0)
    total = np.where(measured, week, 0).sum(axis=0)
    by_hour = np.where(count > 0, total / np.maximum(count, 1), week[measured].mean())
    return np.where(measured, week, by_hour)


def _design(centre: FloatArray, weekday: IntArray) -> FloatArray:
    return np.column_stack([centre, *(weekday == day for day in range(WEEK_DAYS))]).astype(float)


# Daily means, one series per row, to the parameters of each: the slope, the effect of every
# weekday (which is the level at the origin), and the amount of every event.
Estimator = Callable[[FloatArray], FloatArray]


def _estimator(
    model: ForecastModel, centre: FloatArray, weekday: IntArray, events: FloatArray
) -> Estimator:
    design = np.column_stack([_design(centre, weekday), events])
    solve = np.linalg.pinv(design)

    def linear(values: FloatArray) -> FloatArray:
        result: FloatArray = values @ solve.T
        return result

    def huber(values: FloatArray) -> FloatArray:
        """Iteratively reweighted least squares with the MAD as scale."""
        beta = linear(values)
        freedom = np.sqrt(design.shape[0] / (design.shape[0] - design.shape[1]))
        negligible = 1e-12 * np.abs(values).max(axis=1)
        active = np.arange(len(values))
        for _ in range(100):
            residual = np.abs(values[active] - beta[active] @ design.T)
            scale = 1.4826 * np.median(residual, axis=1) * freedom
            inexact = scale > negligible[active]
            active, residual, scale = active[inexact], residual[inexact], scale[inexact]
            if not len(active):
                break
            weight = np.minimum(1, HUBER_K * scale[:, None] / np.maximum(residual, 1e-300))
            normal = (design.T[None] * weight[:, None]) @ design
            updated = np.linalg.solve(normal, ((weight * values[active]) @ design)[..., None])[
                ..., 0
            ]
            change = np.abs((updated - beta[active]) @ design.T).max(axis=1)
            beta[active] = updated
            active = active[change >= 1e-4 * scale]
        return beta

    if model is ForecastModel.LINEAR:
        return linear
    if model is ForecastModel.HUBER:
        return huber

    # Theil-Sen: median slope over pairs of equal weekdays, so the weekly cycle cancels out.
    first, second = np.triu_indices(len(centre), k=1)
    same = weekday[first] == weekday[second]
    first, second = first[same], second[same]
    distance = centre[second] - centre[first]

    def theil_sen(values: FloatArray) -> FloatArray:
        # It knows no further variables, so events are estimated with Huber and taken out.
        amounts = huber(values)[:, 1 + WEEK_DAYS :] if events.size else np.empty((len(values), 0))
        cleaned = values - amounts @ events.T
        slope = np.median((cleaned[:, second] - cleaned[:, first]) / distance, axis=1)
        rest = cleaned - slope[:, None] * centre
        weekdays = [np.median(rest[:, weekday == day], axis=1) for day in range(WEEK_DAYS)]
        return np.column_stack([slope, *weekdays, amounts])

    return theil_sen


def _bootstrap(
    residuals: FloatArray,
    estimate: Estimator,
    daily: FloatArray,
    base: FloatArray,
    future: FloatArray,
) -> tuple[FloatArray, FloatArray]:
    """Moving block bootstrap: resample days in blocks, refit, and add resampled days to the
    forecast. Blocks keep the dependence between neighbouring days.

    Returns the paths, and how far the parameters of every replicate are from the estimate."""
    days, parameters = len(residuals), future.shape[1]
    # A fit is closer to its own data than to new data.
    residuals = np.where(np.isfinite(residuals), residuals, 0) * np.sqrt(days / (days - parameters))
    block = max(2, round(days ** (1 / 3)))
    generator = np.random.default_rng(0)  # equal input gives an equal forecast

    def resample(count: int) -> IntArray:
        starts = generator.integers(0, days - block + 1, size=(REPLICATES, -(-count // block)))
        picked = (starts[..., None] + np.arange(block)).reshape(REPLICATES, -1)[:, :count]
        result: IntArray = picked
        return result

    means = residuals.mean(axis=1)
    smooth = daily - means
    changes = estimate(smooth + means[resample(days)]) - estimate(smooth[None])
    noise = residuals[resample(len(base) // 24)].reshape(REPLICATES, -1)
    return base + changes @ future.T + noise, changes
