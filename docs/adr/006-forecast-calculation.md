# ADR 006: How forecasts are calculated and stored

Status: accepted, 2026-12-17.

## Context

Requests and usage have daily and weekly cycles. A trend fitted to raw measurements is distorted by the
hour and weekday at which the history starts and ends. Capacity runs out at peak hours, while planning
often looks at averages. Node needs depend on CPU, memory and pods together.

## Decision

- Trend models are fitted to daily means with an effect for every weekday. A pattern by hour of the
  week is added afterwards, so every forecast is hourly.
- Two dates are reported for each threshold: when peak hours reach it, and when the average does.
- A date is given only when growth causes it. If the present weekly peak already reaches the threshold,
  it is "already reached".
- Intervals come from a moving block bootstrap of daily residuals, or from past errors for naive models.
- One run covers all five metrics of a cluster with the same period and headroom. Since phase 4 the
  model may differ between metrics (ADR 004).
- NumPy is enough. SciPy, statsmodels and scikit-learn are not added.

## Consequences

- Trend models need 14 days, with every weekday present. Shorter histories can only use naive models.
- Growth is assumed to be constant. Steps and changes of growth are wrong unless
  the event is registered (ADR 007).
- The intervals describe the variation seen in the past. They are too narrow when the history contains
  a step, because the step is treated as growth.
- Forecast points take about 7,200 rows for five metrics and 60 days. Old runs are deleted by the user.
