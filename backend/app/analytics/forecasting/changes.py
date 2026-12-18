"""Finds days that may belong to an unregistered event. Suggestions only: nothing is corrected.

Two filters on daily means without weekday effects and growth:
1. The Hampel filter finds days far from the rolling median: peaks of up to a week.
2. Without those days, a change of level is a day where the median of the week after differs from
   the week before. A change back within three weeks makes it temporary, otherwise it is permanent.
"""

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from app.analytics import averages
from app.analytics.forecasting.events import FloatArray
from app.analytics.forecasting.models import (
    MIN_DAY_HOURS,
    WEEK_HOURS,
    ForecastModel,
    InsufficientDataError,
    forecast,
)

SIDE_DAYS = 7
MAX_TEMPORARY_DAYS = 21
# The usual 3 marked two to three ordinary days in a history of 90.
HAMPEL_LIMIT = 4.0
STEP_LIMIT = 4.0
# Changes below this share of the level are never reported.
MIN_SHARE = 0.03


@dataclass(frozen=True)
class Change:
    # Whole days from the start of the history; the end is the first day after it.
    start_day: int
    end_day: int | None
    amount: float

    @property
    def permanent(self) -> bool:
        return self.end_day is None


def find_changes(history: FloatArray) -> list[Change]:
    days = len(history) // 24
    history = history[len(history) - days * 24 :]
    try:
        fit = forecast(history, ForecastModel.HUBER, 1, intervals=False).fit
    except InsufficientDataError:
        return []
    hours = np.arange(-days * 24, 0)
    rest = (history - fit.pattern[hours % WEEK_HOURS]).reshape(days, 24)
    measured = np.isfinite(rest)
    count = measured.sum(axis=1)
    total = np.where(measured, rest, 0).sum(axis=1)
    daily = np.where(count >= MIN_DAY_HOURS, total / np.maximum(count, 1), np.nan)
    floor = MIN_SHARE * abs(float(np.nanmedian(daily)))

    # Growth would look like spread. The median change over a week ignores single steps and peaks.
    weekly = daily[SIDE_DAYS:] - daily[:-SIDE_DAYS]
    if np.isfinite(weekly).any():
        daily = daily - float(np.nanmedian(weekly)) / SIDE_DAYS * np.arange(days)

    found = _peaks(daily, floor)
    for peak in found:
        daily[peak.start_day : peak.end_day] = np.nan
    levels = _level_changes(daily, floor)
    while levels:
        start, amount = levels.pop(0)
        back = next(
            (
                (day, change)
                for day, change in levels
                if day - start <= MAX_TEMPORARY_DAYS and -1.5 <= change / amount <= -0.5
            ),
            None,
        )
        if back:
            levels.remove(back)
        found.append(Change(start, back[0] if back else None, amount))
    return sorted(found, key=lambda change: change.start_day)


def _level_changes(daily: FloatArray, floor: float) -> list[tuple[int, float]]:
    days = len(daily)
    change = np.full(days + 1, np.nan)
    if days < 2 * SIDE_DAYS:
        return []
    weeks = sliding_window_view(daily, SIDE_DAYS)
    middle = averages.median(weeks, 1)
    middle[np.isfinite(weeks).sum(axis=1) <= SIDE_DAYS // 2] = np.nan
    # The week that starts at a day, compared with the one that ends before it.
    change[SIDE_DAYS : days - SIDE_DAYS + 1] = middle[SIDE_DAYS:] - middle[:-SIDE_DAYS]
    if not np.isfinite(change).any():
        return []
    usual = float(np.nanmedian(change))
    spread = 1.4826 * float(np.nanmedian(np.abs(change - usual)))
    jump = np.where(np.isfinite(change), change - usual, 0)
    # A day without measurements takes the value of the day before.
    known = np.maximum.accumulate(np.where(np.isfinite(daily), np.arange(days), 0))
    filled = daily[known]
    found: list[tuple[int, float]] = []
    while True:
        size = np.abs(jump)
        top = int(size.argmax())
        if size[top] <= max(STEP_LIMIT * spread, floor):
            return sorted(found)
        # Medians stay high for several days around a change; the change itself is the sharpest.
        near = [
            day
            for day in range(max(top - SIDE_DAYS + 1, 1), min(top + SIDE_DAYS, days))
            if size[day] >= 0.8 * size[top]
        ]
        sign = float(np.sign(jump[top]))
        sharpness = [np.nan_to_num(sign * (filled[day] - filled[day - 1])) for day in near]
        day = near[int(np.argmax(sharpness))]
        found.append((day, float(jump[top])))
        jump[max(day - SIDE_DAYS + 1, 0) : day + SIDE_DAYS] = 0


def _peaks(daily: FloatArray, floor: float) -> list[Change]:
    """Hampel filter with one spread for the whole history: two quiet weeks do not make the next
    ordinary day unusual, and a long peak does not hide itself."""
    days = len(daily)
    measured = np.isfinite(daily)
    padded = np.pad(daily, SIDE_DAYS, constant_values=np.nan)
    near = averages.median(sliding_window_view(padded, 2 * SIDE_DAYS + 1), 1)
    distance = np.where(measured, daily - near, 0)
    spread = 1.4826 * float(np.median(np.abs(distance[measured])))
    unusual = np.abs(distance) > max(HAMPEL_LIMIT * spread, floor)
    found = []
    day = 0
    while day < days:
        end = day
        while end < days and unusual[end] and distance[end] * distance[day] > 0:
            end += 1
        if end > day:
            found.append(Change(day, end, float(distance[day:end].mean())))
        day = max(end, day + 1)
    return found
