# ADR 004: Forecast model selection

Status: accepted, 2026-12-17, after the backtests of phase 4.

## Context

Initial history is short (about two weeks of real data), company decisions cause jumps, and engineers
must be able to explain a forecast.

## Decision

- Start with naive, seasonal naive, linear, Huber, Theil-Sen and exponential smoothing. No deep learning.
- Exponential smoothing stays: it was the best choice one day ahead for most metrics of the example
  clusters. It is not useful for long horizons.
- Select models by rolling-origin backtest, separately for each horizon.
- Use a more complex model only when it clearly beats the naive baselines on unseen data. When results
  are close, choose the simpler model.
- If history is too short to backtest a horizon, label the forecast as unvalidated.

## Consequences

- Automatic selection may choose a naive model. That is a correct result. It happened for running pods
  and for horizons up to 14 days after an unregistered migration.
- Results of the tests are in `STATISTICAL_MODELS.md`. The rule below was not changed after them.

## Selection rule

Written on 2026-12-17, before the first backtest was run.

1. All models are tested at the same origins. The measure is the MAE at the chosen horizon.
2. The baseline is the better of naive and seasonal naive.
3. Another model is chosen only if its MAE is at least 10% lower than the baseline and it is better in at
   least 60% of the test windows.
4. Of the models within 5% of the best one, the simplest is taken: exponential smoothing, linear, Huber,
   Theil-Sen.
5. Without any test window Huber regression is used and labeled as not tested.

Added during implementation: errors that differ only by rounding count as equal in step 4.
