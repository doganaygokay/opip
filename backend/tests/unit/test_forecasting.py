"""Models are checked on series whose answer is known. Tolerances come from TEST_PLAN.md."""

import numpy as np
import pytest

from app.analytics.forecasting.capacity import CrossingStatus, crossings, nodes_needed
from app.analytics.forecasting.events import FloatArray
from app.analytics.forecasting.models import (
    Forecast,
    ForecastModel,
    InsufficientDataError,
    forecast,
)
from app.synthetic.params import ClusterParams, SyntheticParams
from app.synthetic.simulation import simulate

TREND = [ForecastModel.LINEAR, ForecastModel.HUBER, ForecastModel.THEIL_SEN]
ALL = list(ForecastModel)


def series(days: int, growth: float = 2.0, level: float = 300.0, season: float = 0.0) -> FloatArray:
    """Hourly values that arrive at the level at the origin."""
    hours = np.arange(-days * 24, 0)
    weekend = (hours // 24) % 7 >= 5
    cycle = np.sin(2 * np.pi * hours / 24) - 0.8 * weekend
    result: FloatArray = level + growth * (hours + 0.5) / 24 + season * cycle
    return result


@pytest.mark.parametrize("model", TREND)
@pytest.mark.parametrize("days", [14, 17, 28, 90])
@pytest.mark.parametrize("season", [0, 60])
def test_known_growth_is_recovered(model: ForecastModel, days: int, season: float) -> None:
    result = forecast(series(days, season=season), model, 7)
    assert result.fit.slope == pytest.approx(2, rel=0.001)
    # The continuation of the series itself, including its daily and weekly cycle.
    future = series(days + 7, season=season, level=314)[-7 * 24 :]
    assert result.values == pytest.approx(future, rel=0.001)


@pytest.mark.parametrize("model", TREND)
def test_growth_survives_missing_observations(model: ForecastModel) -> None:
    history = series(28, season=60)
    history[100:190] = np.nan
    history[400:408] = np.nan  # part of a day
    history[np.random.default_rng(1).random(len(history)) < 0.05] = np.nan
    assert forecast(history, model, 7).fit.slope == pytest.approx(2, rel=0.02)


def test_a_temporary_peak_misleads_huber_less_than_linear() -> None:
    noise = np.random.default_rng(1).normal(0, 3, 28 * 24)
    history = series(28) + noise
    history[-4 * 24 : -2 * 24] += 150
    errors = {model: abs(forecast(history, model, 7).fit.slope - 2) for model in TREND}
    assert errors[ForecastModel.HUBER] < errors[ForecastModel.LINEAR] / 2
    assert errors[ForecastModel.THEIL_SEN] < errors[ForecastModel.LINEAR] / 2


def test_a_permanent_step_is_not_solved_by_robust_models() -> None:
    """Documented limitation: a step looks like growth until events are registered (phase 4)."""
    history = series(28, growth=0)
    history[-14 * 24 :] += 60
    for model in TREND:
        assert forecast(history, model, 7).fit.slope > 1


def test_naive_models_repeat_the_past() -> None:
    history = series(28, growth=0, season=60)
    naive = forecast(history, ForecastModel.NAIVE, 3)
    assert set(naive.values) == {history[-1]}
    seasonal = forecast(history, ForecastModel.SEASONAL_NAIVE, 10)
    assert seasonal.values[:168] == pytest.approx(history[-168:])
    assert seasonal.values[168:] == pytest.approx(history[-168:][: 3 * 24])
    history[-30] = np.nan
    filled = forecast(history, ForecastModel.SEASONAL_NAIVE, 7)
    assert filled.values[168 - 30] == pytest.approx(history[-168 - 30])


@pytest.mark.parametrize(
    ("model", "days"),
    [(ForecastModel.SEASONAL_NAIVE, 6), *((model, 13) for model in TREND), (ALL[0], 0)],
)
def test_too_little_history_is_refused(model: ForecastModel, days: int) -> None:
    with pytest.raises(InsufficientDataError, match="needs at least"):
        forecast(series(days), model, 7)


def test_history_with_too_many_gaps_is_refused() -> None:
    history = series(14)
    history[: 5 * 24] = np.nan
    with pytest.raises(InsufficientDataError, match="there are 9 such days"):
        forecast(history, ForecastModel.LINEAR, 7)
    history[-24:] = np.nan
    with pytest.raises(InsufficientDataError, match="last 24 hours"):
        forecast(history, ForecastModel.NAIVE, 7)


def test_no_interval_without_enough_history() -> None:
    short = forecast(series(20), ForecastModel.HUBER, 7)
    assert (short.interval_days, short.slope_interval) == (0, None)
    assert forecast(series(21), ForecastModel.HUBER, 7).interval_days == 7
    # 28 days hold 21 origins for at most a week ahead.
    assert forecast(series(28), ForecastModel.NAIVE, 30).interval_days == 7
    assert forecast(series(28), ForecastModel.SEASONAL_NAIVE, 30).interval_days == 7


def noisy(generator: np.random.Generator, days: int) -> FloatArray:
    """Daily AR(1) deviations with a coefficient of 0.5, plus hourly noise."""
    daily = np.zeros(days + 20)
    for day in range(1, len(daily)):
        daily[day] = 0.5 * daily[day - 1] + generator.normal(0, 8)
    result: FloatArray = np.repeat(daily[20:], 24) + generator.normal(0, 4, days * 24)
    return result


@pytest.mark.parametrize("model", [ForecastModel.SEASONAL_NAIVE, *TREND])
def test_interval_coverage(model: ForecastModel) -> None:
    generator = np.random.default_rng(7)
    covered: dict[int, list[float]] = {80: [], 95: []}
    for _ in range(100):
        growth = 1.0 if model.has_trend else 0.0
        full = series(70, growth=growth, level=400, season=40) + noisy(generator, 70)
        result = forecast(full[: 56 * 24], model, 14)
        actual = full[56 * 24 :]
        for level, shares in covered.items():
            inside = (actual >= result.lower[level]) & (actual <= result.upper[level])
            shares.append(float(inside.mean()))
    assert 0.70 <= np.mean(covered[80]) <= 0.90
    assert 0.88 <= np.mean(covered[95]) <= 1


@pytest.mark.parametrize("model", ALL)
def test_equal_input_gives_an_equal_forecast(model: ForecastModel) -> None:
    history = series(28) + noisy(np.random.default_rng(3), 28)
    first, second = (forecast(history, model, 5) for _ in range(2))
    assert np.array_equal(first.values, second.values)
    assert np.array_equal(first.upper[95], second.upper[95])
    assert (first.lower[95] <= first.lower[80]).all()


@pytest.mark.parametrize(("days", "tolerance"), [(28, 0.20), (90, 0.05)])
@pytest.mark.parametrize("model", TREND)
def test_growth_of_a_generated_cluster(model: ForecastModel, days: int, tolerance: float) -> None:
    params = SyntheticParams(
        name="known",
        days=days,
        resolution_minutes=60,
        deployments=0,
        peaks_per_month=0,
        events_per_month=0,
        clusters=[ClusterParams(cluster_id="known", cpu_growth_per_day=2)],
    )
    simulation = simulate(params, 0)
    [values] = [
        item.values
        for frame in simulation.frames
        for item in frame.series
        if item.metric == "cluster_cpu_request"
    ]
    assert forecast(np.asarray(values, float), model, 7).fit.slope == pytest.approx(
        2, rel=tolerance
    )


def linear(history: FloatArray, horizon: int = 30) -> Forecast:
    return forecast(history, ForecastModel.LINEAR, horizon)


def test_crossing_of_a_known_trend() -> None:
    # 300 now, 2 a day: 340 is reached after exactly 20 days.
    result = crossings(linear(series(28)), 340)
    assert result.average.status is CrossingStatus.REACHED
    assert result.average.hour == pytest.approx(20 * 24, abs=1)
    assert result.peak.hour == pytest.approx(20 * 24, abs=1)


def test_peaks_reach_the_limit_before_the_average() -> None:
    result = crossings(linear(series(28, season=30)), 340)
    assert result.peak.hour is not None
    assert result.average.hour is not None
    assert result.peak.hour < result.average.hour - 5 * 24
    assert result.earliest_hour is not None
    assert result.earliest_hour <= result.peak.hour


@pytest.mark.parametrize("growth", [0, -2])
@pytest.mark.parametrize("season", [0, 30])
@pytest.mark.parametrize("model", TREND)
def test_no_date_without_growth(model: ForecastModel, growth: float, season: float) -> None:
    result = crossings(forecast(series(28, growth, season=season), model, 90), 340)
    assert result.peak.status is result.average.status is CrossingStatus.NOT_GROWING
    assert (result.peak.hour, result.average.hour, result.earliest_hour) == (None, None, None)


def test_exceeded_and_beyond_the_horizon() -> None:
    result = linear(series(28), 14)
    assert crossings(result, 300).peak.status is CrossingStatus.EXCEEDED
    beyond = crossings(result, 400)
    assert beyond.peak.status is CrossingStatus.BEYOND_HORIZON
    assert beyond.peak.hour is None


def test_falling_demand_never_becomes_negative() -> None:
    result = linear(series(28, growth=-9, level=20), 30)
    assert result.values.min() == 0
    assert result.lower[95].min() == 0


def test_nodes_follow_the_scarcest_resource() -> None:
    need = nodes_needed(
        {"cpu": 480, "memory": 500, "pods": 2100},
        {"cpu": 60, "memory": 240, "pods": 250},
        headroom_pct=20,
    )
    # 480 / 48 is exactly 10; 500 / 192 is 2.6; 2100 / 200 is 10.5.
    assert {name: item.nodes for name, item in need.items()} == {
        "cpu": 10,
        "memory": 3,
        "pods": 11,
    }
