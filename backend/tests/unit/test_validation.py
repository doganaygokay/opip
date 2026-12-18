"""Backtests, model choice and events on series whose answer is known. Tolerances: TEST_PLAN.md."""

from dataclasses import replace

import numpy as np
import pytest

from app.analytics.forecasting.backtest import (
    BASELINES,
    Evidence,
    Window,
    check_interval,
    choose,
    evaluate,
    origins,
    score,
    select,
    usable_windows,
    widen,
)
from app.analytics.forecasting.capacity import CrossingStatus, crossings
from app.analytics.forecasting.changes import find_changes
from app.analytics.forecasting.events import Event, FloatArray, Shape, ShapeKind, known_at
from app.analytics.forecasting.models import ForecastModel, forecast
from app.synthetic.params import ClusterParams, Scenario, SyntheticParams
from app.synthetic.simulation import simulate
from tests.unit.test_forecasting import ALL, TREND, noisy, series


def event(
    kind: ShapeKind,
    start: float,
    end: float | None = None,
    amount: float | None = None,
    repeat: int | None = None,
) -> Event:
    return Event(1, "Migration", Shape(kind, start, end, repeat), amount)


def with_effect(history: FloatArray, item: Event, amount: float) -> FloatArray:
    result: FloatArray = history + amount * item.shape.at(np.arange(-len(history), 0))
    return result


# Events


@pytest.mark.parametrize("model", TREND)
@pytest.mark.parametrize(
    ("item", "amount"),
    [
        (event(ShapeKind.STEP, -20), 80),
        (event(ShapeKind.PULSE, -15, -5), 90),
        (event(ShapeKind.RAMP, -20), 3),
        (event(ShapeKind.PULSE, -35.5, -33.5, repeat=10), 50),
    ],
)
def test_past_events_are_separated_from_growth(
    model: ForecastModel, item: Event, amount: float
) -> None:
    noise = noisy(np.random.default_rng(1), 42) / 8
    result = forecast(with_effect(series(42, season=40) + noise, item, amount), model, 30, [item])
    [effect] = result.fit.effects
    assert effect.estimated
    assert effect.amount == pytest.approx(amount, rel=0.1)
    assert effect.low is not None
    assert effect.high is not None
    assert effect.low < effect.amount < effect.high
    assert result.fit.slope == pytest.approx(2, rel=0.1)
    # What follows: the same growth and the event as it goes on, once.
    clean = series(72, level=360, season=40)
    expected = clean[-30 * 24 :] + amount * item.shape.at(np.arange(30 * 24))
    assert result.values.mean() == pytest.approx(expected.mean(), rel=0.02)


@pytest.mark.parametrize("model", ALL)
def test_a_planned_event_is_added_once_from_its_start(model: ForecastModel) -> None:
    history = series(42, season=40)
    planned = event(ShapeKind.STEP, 10, amount=100)
    usual, changed = forecast(history, model, 20), forecast(history, model, 20, [planned])
    assert changed.values[: 10 * 24] == pytest.approx(usual.values[: 10 * 24])
    assert changed.values[10 * 24 :] == pytest.approx(usual.values[10 * 24 :] + 100)
    assert changed.fit.growth == pytest.approx(usual.fit.growth)
    if usual.interval_days >= 11:
        last = usual.interval_days * 24 - 1
        assert changed.upper[80][last] == pytest.approx(usual.upper[80][last] + 100)


@pytest.mark.parametrize("model", TREND)
def test_a_past_event_is_not_added_again(model: ForecastModel) -> None:
    """The stated amount is wrong on purpose: the history decides, and the level stays."""
    done = event(ShapeKind.STEP, -14, amount=500)
    history = with_effect(series(42, growth=0), done, 60)
    result = forecast(history, model, 10, [done])
    assert result.values == pytest.approx(np.full(240, 360), abs=0.5)
    assert result.fit.present_level == pytest.approx(360, abs=0.5)


def test_a_very_recent_step_uses_the_stated_amount() -> None:
    recent = event(ShapeKind.STEP, -1, amount=60)
    history = with_effect(series(42), recent, 60)
    result = forecast(history, ForecastModel.HUBER, 10, [recent])
    assert [effect.estimated for effect in result.fit.effects] == [False]
    assert result.fit.slope == pytest.approx(2, rel=0.01)
    assert result.values[0] == pytest.approx(360, abs=1)
    unknown = forecast(history, ForecastModel.HUBER, 10, [replace(recent, amount=None)])
    assert unknown.fit.effects == ()
    assert "cannot be told apart" in unknown.notes[0]


def test_events_outside_the_period_change_nothing() -> None:
    outside = [
        event(ShapeKind.PULSE, -60, -50, 100),
        event(ShapeKind.STEP, -60, amount=100),
        event(ShapeKind.STEP, 40, amount=100),
    ]
    result = forecast(series(28), ForecastModel.HUBER, 7, outside)
    assert (result.fit.effects, result.notes) == ((), ())


def test_a_planned_event_without_an_amount_is_reported() -> None:
    result = forecast(series(28), ForecastModel.HUBER, 7, [event(ShapeKind.STEP, 2)])
    assert result.fit.effects == ()
    assert "no expected change" in result.notes[0]


@pytest.mark.parametrize("model", [ForecastModel.HUBER, ForecastModel.NAIVE])
def test_events_move_the_crossing_date(model: ForecastModel) -> None:
    history = series(28, growth=0)

    def crossing(amount: float) -> tuple[CrossingStatus, int | None]:
        planned = event(ShapeKind.STEP, 15, amount=amount)
        found = crossings(forecast(history, model, 30, [planned]), 380)
        return found.peak.status, found.peak.hour

    assert crossing(100) == (CrossingStatus.REACHED, 15 * 24)
    assert crossing(9) == (CrossingStatus.NOT_GROWING, None)
    # A node that leaves lowers the limit from that hour on.
    limits = np.where(np.arange(30 * 24) < 5 * 24, 380.0, 290.0)
    assert crossings(forecast(history, model, 30), 380, limits).peak.hour == 5 * 24


# Leakage


@pytest.mark.parametrize("model", ALL)
def test_the_future_never_reaches_a_backtest(model: ForecastModel) -> None:
    history = series(60, season=40) + noisy(np.random.default_rng(2), 60)
    origin = 40
    changed = history.copy()
    changed[origin * 24 :] = changed[origin * 24 :][::-1] * 3 + 1000
    [before] = evaluate(history, model, [14], [origin])[14]
    [after] = evaluate(changed, model, [14], [origin])[14]
    assert np.array_equal(before.predicted, after.predicted)
    assert before.scale == after.scale
    assert not np.array_equal(before.actual, after.actual)
    # And it is the forecast somebody would have made on that day.
    assert np.array_equal(before.predicted, forecast(history[: origin * 24], model, 14).values)


def test_later_events_and_stated_amounts_are_hidden_from_a_backtest() -> None:
    events = (
        event(ShapeKind.STEP, -30, amount=50),
        event(ShapeKind.STEP, -10, amount=70),
        event(ShapeKind.PULSE, -22, -15, 90),
        event(ShapeKind.PULSE, -40, -35, 90),
    )
    known = known_at(events, 20)
    assert [(item.shape.kind, item.shape.start, item.shape.end) for item in known] == [
        (ShapeKind.STEP, -10, None),
        (ShapeKind.STEP, -2, None),  # still going on, so its end is unknown
        (ShapeKind.PULSE, -20, -15),
    ]
    assert {item.amount for item in known} == {None}


@pytest.mark.parametrize("model", TREND)
def test_an_unstarted_event_does_not_change_a_backtest(model: ForecastModel) -> None:
    step = event(ShapeKind.STEP, -15, amount=80)
    history = with_effect(series(60), step, 80)
    [plain] = evaluate(history, model, [7], [40])[7]
    [informed] = evaluate(history, model, [7], [40], events=(step,))[7]
    assert np.array_equal(plain.predicted, informed.predicted)


# Scores


def window(origin: int, actual: FloatArray, errors: FloatArray, scale: float = 2.0) -> Window:
    inside = {
        level: np.where(np.isfinite(errors), np.abs(errors) <= level / 40, np.nan)
        for level in (80, 95)
    }
    return Window(origin, errors, actual, actual + errors, inside, None, scale)


def test_scores_equal_the_values_calculated_by_hand() -> None:
    actual = np.full(24, 10.0)
    errors = np.array([1.0, -3.0] * 12)
    errors[0] = np.nan
    result = score([window(21, actual, errors), window(22, actual * 2, np.full(24, 2.0))], 24, 1)
    assert result is not None
    # 11 times 1, 12 times -3 and 24 times 2: 47 measured hours.
    assert (result.windows, result.independent, result.observations) == (2, 3, 47)
    assert result.mae == pytest.approx(95 / 47)
    assert result.rmse == pytest.approx(np.sqrt((11 + 108 + 96) / 47))
    assert result.bias == pytest.approx((11 - 36 + 48) / 47)
    assert result.wape == pytest.approx(100 * 95 / (23 * 10 + 24 * 20))
    assert result.mape == pytest.approx(100 * (11 * 0.1 + 12 * 0.3 + 24 * 0.1) / 47)
    assert result.mase == pytest.approx(95 / (2 * 47))
    assert result.coverage[80] == pytest.approx(100 * 35 / 47)
    assert result.evidence is Evidence.LIMITED


def test_zero_measurements_give_no_relative_errors() -> None:
    zeros = score([window(21, np.zeros(24), np.ones(24), 0.0)], 24, 1)
    assert zeros is not None
    assert (zeros.mape, zeros.wape, zeros.mase, zeros.mae) == (None, None, None, 1)
    some = score([window(21, np.array([0.0, 2.0] * 12), np.ones(24))], 24, 1)
    assert some is not None
    assert (some.mape, some.wape) == (None, 100)


def test_long_horizons_need_long_history() -> None:
    assert origins(21) == []
    assert origins(28) == [21, 22, 23, 24, 25, 26, 27]
    spread = origins(365)
    assert 12 <= len(spread) <= 24
    assert {day % 7 for day in spread} == set(range(7))
    untested = choose(series(28), 30)
    assert (untested.evidence, untested.model) == (Evidence.NONE, ForecastModel.HUBER)
    assert "too short to test" in untested.reason
    assert choose(series(28), 7).evidence is Evidence.LIMITED
    assert choose(series(90), 7).evidence is Evidence.SUFFICIENT
    assert choose(series(90), 30).evidence is Evidence.LIMITED
    assert usable_windows(28, 7) == []
    assert usable_windows(90, 7) == [14, 28, 60]


@pytest.mark.parametrize("model", [ForecastModel.SEASONAL_NAIVE, *TREND])
def test_backtest_coverage(model: ForecastModel) -> None:
    generator = np.random.default_rng(11)
    covered: dict[int, list[float]] = {80: [], 95: []}
    for _ in range(20):
        growth = 1.0 if model.has_trend else 0.0
        history = series(120, growth=growth, level=500, season=40) + noisy(generator, 120)
        starts = [day for day in origins(120) if day >= 35]
        result = score(evaluate(history, model, [14], starts)[14], 120, 14)
        assert result is not None
        for level, shares in covered.items():
            share = result.coverage[level]
            assert share is not None
            shares.append(share)
    assert 65 <= np.mean(covered[80]) <= 90
    assert 85 <= np.mean(covered[95]) <= 100


# Model choice


def test_an_interval_that_was_too_narrow_is_widened() -> None:
    rng = np.random.default_rng(3)
    quiet = series(84, season=40) + noisy(rng, 84) / 8
    step = with_effect(quiet, event(ShapeKind.STEP, -42), 100)
    model = ForecastModel.LINEAR
    narrow = check_interval(step, model, 14)
    assert narrow is not None
    assert narrow.tests == len([origin for origin in origins(84) if origin + 14 <= 84])
    assert narrow.inside < 70
    assert 1 < narrow.factors[80] <= 5
    assert check_interval(quiet[: 25 * 24], model, 3) is None

    made = forecast(step, model, 14)
    wider = widen(made, narrow.factors)
    above, below = made.upper[80] - made.values, made.values - made.lower[80]
    np.testing.assert_allclose(wider.upper[80] - wider.values, above * narrow.factors[80])
    np.testing.assert_allclose(wider.values - wider.lower[80], below * narrow.factors[80])
    assert (wider.upper[95] >= wider.upper[80]).all()
    assert (wider.lower[95] <= wider.lower[80]).all()


def test_an_interval_that_was_wide_enough_is_kept() -> None:
    made = forecast(
        series(40, season=40) + noisy(np.random.default_rng(3), 40), ForecastModel.LINEAR, 7
    )
    same = widen(made, {80: 1.0, 95: 1.0})
    for level in (80, 95):
        np.testing.assert_allclose(same.lower[level], made.lower[level])
        np.testing.assert_allclose(same.upper[level], made.upper[level])


def generated_hourly(seed: int, days: int) -> dict[str, FloatArray]:
    """Cluster metrics of a growing cluster with random events."""
    params = SyntheticParams(
        name="known",
        days=days,
        seed=seed,
        resolution_minutes=60,
        deployments=0,
        clusters=[ClusterParams(cluster_id="known")],
    )
    return {
        item.metric: np.asarray(item.values, float)
        for frame in simulate(params, 0).frames
        if frame.level == "cluster"
        for item in frame.series
    }


def test_widened_intervals_hold_on_later_data() -> None:
    """Generated clusters with steps that nobody registered; nothing later is used to widen."""
    inside: dict[int, list[float]] = {80: [], 95: []}
    for seed in range(8):
        histories = generated_hourly(seed, 90)
        for metric in ("cluster_cpu_request", "cluster_memory_request"):
            past, later = histories[metric][: -7 * 24], histories[metric][-7 * 24 :]
            model = choose(past, 7).model
            test = check_interval(past, model, 7)
            assert test is not None
            made = widen(forecast(past, model, 7), test.factors)
            for level, shares in inside.items():
                shares.append(
                    float(np.mean((later >= made.lower[level]) & (later <= made.upper[level])))
                )
    assert 65 <= 100 * np.mean(inside[80]) <= 95
    # The standard error with eight clusters is about 7 points.
    assert 80 <= 100 * np.mean(inside[95]) <= 100


def test_growth_selects_a_trend_model() -> None:
    generator = np.random.default_rng(4)
    chosen = []
    for _ in range(10):
        noise = generator.normal(0, 3, 90).repeat(24)
        chosen.append(choose(series(90, season=40) + noise, 14).model)
    assert sum(model.has_trend for model in chosen) >= 9


def test_constant_demand_selects_a_model_without_growth() -> None:
    generator = np.random.default_rng(5)
    chosen = []
    for _ in range(10):
        noise = generator.normal(0, 6, 90).repeat(24)
        chosen.append(choose(series(90, growth=0, season=40) + noise, 14).model)
    assert sum(not model.has_trend for model in chosen) >= 8


def test_the_simpler_of_nearly_equal_models_wins() -> None:
    actual = np.full(24, 100.0)

    def errors(size: float) -> list[Window]:
        return [window(21 + day, actual, np.full(24, size)) for day in range(6)]

    baselines = {ForecastModel.NAIVE: errors(12), ForecastModel.SEASONAL_NAIVE: errors(10)}
    chosen = select(
        {**baselines, ForecastModel.LINEAR: errors(5.2), ForecastModel.HUBER: errors(5)}, 27, 1
    )
    assert chosen.model is ForecastModel.LINEAR
    assert "48% lower" in chosen.reason
    # 9.5 is better than 10, but not clearly.
    assert select({**baselines, ForecastModel.HUBER: errors(9.5)}, 27, 1).model in BASELINES


# Ground truth of generated clusters


def generated(scenario: Scenario) -> tuple[FloatArray, list[Event]]:
    """CPU requests and the true events. The models are told when they happened, not how much."""
    params = SyntheticParams(
        name="known",
        days=90,
        scenario=scenario,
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
    events = {
        Scenario.PERMANENT_MIGRATION: [event(ShapeKind.STEP, -36)],
        Scenario.TEMPORARY_PEAKS: [
            event(ShapeKind.PULSE, start - 90, start - 90 + length)
            for start, length in ((27, 3), (49.5, 2), (72, 4))
        ],
    }[scenario]
    return np.asarray(values, float), events


@pytest.mark.parametrize("model", TREND)
@pytest.mark.parametrize(
    ("scenario", "tolerance"),
    [(Scenario.PERMANENT_MIGRATION, 0.10), (Scenario.TEMPORARY_PEAKS, 0.05)],
)
def test_registered_events_recover_the_true_growth(
    model: ForecastModel, scenario: Scenario, tolerance: float
) -> None:
    history, events = generated(scenario)
    assert forecast(history, model, 7, events).fit.slope == pytest.approx(2, rel=tolerance)
    if scenario is Scenario.PERMANENT_MIGRATION:
        assert forecast(history, model, 7).fit.slope > 2 * 1.25


def test_generated_events_are_suggested_as_what_they_are() -> None:
    [migration] = find_changes(generated(Scenario.PERMANENT_MIGRATION)[0])
    assert migration.permanent
    assert migration.start_day == pytest.approx(54, abs=2)
    peaks = find_changes(generated(Scenario.TEMPORARY_PEAKS)[0])
    assert [change.permanent for change in peaks] == [False, False, False]


# Suggestions


@pytest.mark.parametrize(("length", "share"), [(None, 0.10), (3, 0.15), (10, 0.15)])
def test_peaks_and_permanent_changes_are_distinguished(length: int | None, share: float) -> None:
    generator = np.random.default_rng(6)
    correct = 0
    for _ in range(20):
        start = int(generator.integers(20, 60))
        history = series(90, growth=1, level=400, season=40) + generator.normal(0, 8, 90).repeat(24)
        end = None if length is None else (start + length) * 24
        history[start * 24 : end] += 400 * share
        found = [change for change in find_changes(history) if abs(change.start_day - start) <= 2]
        correct += len(found) == 1 and found[0].permanent == (length is None)
    assert correct >= 18


def test_ordinary_weeks_give_hardly_any_suggestion() -> None:
    generator = np.random.default_rng(8)
    counts = []
    for _ in range(20):
        noise = generator.normal(0, 8, 90).repeat(24)
        counts.append(len(find_changes(series(90, season=40, level=400) + noise)))
    assert np.mean(counts) <= 1
    assert find_changes(series(10)) == []
