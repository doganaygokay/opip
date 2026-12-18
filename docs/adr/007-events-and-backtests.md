# ADR 007: Business events and backtests

Status: accepted, 2026-12-17.

## Context

A lasting step in the history looks like growth to every model. Engineers often know when something
changed, but rarely by how much. Plans for the future have the opposite problem: the amount is an
assumption. A backtest must not benefit from knowledge that did not exist at the time.

## Decision

- The effect of a past event is estimated together with the growth, as one more column of the regression.
  The stated amount is used only when the data cannot tell the two apart, for example for a step of two
  days ago, and for events in the future.
- Measurements are never corrected. An event that has happened is in the data and is not added again.
- Unusual days are suggested, not corrected. A filter cannot know whether a change is a business decision.
- What-if events are the same records with a flag. They count only when a forecast names them.
- Events belong to a dataset, not only to a cluster.
- In a backtest an event is hidden until it starts, its stated amount is always hidden, and the end of an
  event is hidden until it has passed.
- All models are compared at the same start days. Training windows are compared at the same start days too.

## Consequences

- An engineer needs only the date of a past event.
- Naive models and exponential smoothing use planned events only.
- A step and a change of growth at nearly the same time cannot be separated. The forecast says so.
- A backtest is strict: it does not credit a model for events that were announced in advance.
- A forecast with the automatic model takes longer, because it tests all models first.
