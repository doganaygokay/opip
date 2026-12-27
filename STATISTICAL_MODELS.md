# Statistical models

**Status:** implemented in `backend/app/analytics/forecasting` and `backend/app/analytics/rightsizing`.
Parameter values marked *initial* must be justified by tests.

Notation: `y(t)` observed demand, `ŷ(t)` forecast, `h` horizon, `m` seasonal period, `C(t)` capacity.

## Forecast models

| Model | Formula | Assumes | Fails when |
|---|---|---|---|
| Naive | `ŷ(T+h) = y(T)` | No trend or seasonality | Any steady growth |
| Seasonal naive | `ŷ(T+h) = y(T+h-m·k)`, `k = ceil(h/m)` | Stable seasonal pattern | Growth or level changes |
| Linear (OLS) | `y = β0 + β1·t + ε` | Constant growth, no outliers | Peaks near the ends pull the slope |
| Huber | OLS with linear loss for large residuals | Outliers are a minority | A long peak or a permanent step |
| Theil-Sen | Slope is the median of pairwise slopes | Under about 29% contaminated points | Step changes; costly on long series |
| Exponential smoothing | `l(t) = α·y(t) + (1-α)·l(t-1)` | Slowly changing level | Trend, unless a trend term is added |

Requests move in steps and usage moves in cycles, so the two are modeled separately. Regression on
requests describes the average growth between steps.

### From measurements to a forecast

1. Measurements are averaged per hour. Days are 24 hours counted back from the newest full hour.
2. The mean of every day with at least 12 measured hours is calculated. The average daily cycle is removed
   first, so missing hours do not shift it. Missing days stay missing.
3. Trend models estimate the growth per day together with one effect per weekday. Theil-Sen compares only
   equal weekdays, at least a week apart. Huber uses `k = 1.345` and the MAD as scale.
4. The pattern by hour of the week is the mean (linear) or median (Huber, Theil-Sen) of what the trend
   leaves over.
5. `forecast = level + growth · days + pattern(hour of the week)`, never below zero.

Trend models need 14 days of history, 10 of them usable, with every weekday. Seasonal naive needs 7 days.

## Capacity crossing

For constant capacity and positive growth: `time to capacity = (C·u - y_now) / β1`, for threshold `u`.

In general the crossing is the first `t` in the horizon where `ŷ(t) ≥ u·C(t)`. OPIP assumes that
the newest measured capacity stays, so `C` is constant.

Two dates are calculated: for the forecast with its daily and weekly peaks, and for the trend alone (the
average). The date for the upper bound of the 80% interval shows how early it could happen at one hour.

- Zero or negative growth: no date. Report "not reached".
- Crossing after the horizon: report "not within N days", not an extrapolated date.
- Already above the threshold at the present level: report "already reached". For peaks this compares the
  highest hour of the weekly pattern, so a date always means that growth caused the crossing.

## Nodes required

For each resource `r` (CPU, memory, pods) with demand `D_r`, allocatable per node `a_r` and target
utilization `u`:

```text
nodes      = max over r of ceil(D_r / (a_r · u))
additional = max(0, nodes - current nodes)
```

`D_r` is the highest hour of the forecast, from requests and running pods. `u` is 1 minus the headroom.
Without all three resources no number is given.

This is theoretical: it ignores fragmentation, affinity, taints and node failure, and assumes equal
nodes. The UI must say so.

## Prediction intervals

A prediction interval covers a future observation; a confidence interval covers the estimated mean.
OPIP shows prediction intervals, at 80% and 95%.

Residuals are autocorrelated, so the textbook OLS interval is too narrow.

- **Trend models:** moving block bootstrap with 400 replicates. Whole days of residuals are drawn in
  blocks of about `n^(1/3)` days, the model is fitted again, and drawn days are added to its forecast. This
  covers the uncertainty of the growth and the variation around it. It needs 21 usable days.
- **Naive models:** the errors the model would have made in the past, separately for each number of days
  ahead. It needs 21 past forecasts, so the interval can end before the horizon does.

With too little data there is no interval and the UI says why.

Measured on 100 generated series with autocorrelated noise, 56 days of history and 14 days ahead: the 80%
interval covered 74 to 78% and the 95% interval 92 to 94% of the values. The intervals are slightly too
narrow.

**Steps are not covered.** A lasting step in the history, such as a mass deployment, is fitted as growth.
In the example dataset (seed 42, 90 days) two clusters with such steps grow by 1.2 and 1.4 cores per
day; Huber regression estimated 1.35 and 1.50, and the 95% intervals did not contain the true values.
Registering the event corrects this (see below).

**Widened from past data.** Each forecast tests its own intervals at its horizon on past data, with the same
rolling origins as the backtest. For every later measurement, `distance from the forecast / distance from the
forecast to the bound` says how many times as wide the interval should have been. The factor is the 80th
percentile of these ratios for the 80% interval and the 95th for the 95% interval, at least 1 and at most 5. It
needs three tests. An interval is never made narrower. From 1.1 on, the forecast says what was found and by how much the
interval was widened. With fewer tests the interval stays as calculated.

## Backtesting

Rolling origin: fit on data up to `T`, forecast `h` ahead, compare, move `T` forward. Every step that
learns from data, including outlier filters and scaling, is fitted inside the training window only.

| Metric | Definition | Note |
|---|---|---|
| MAE | `mean(abs(y - ŷ))` | In the metric's unit |
| RMSE | `sqrt(mean((y - ŷ)²))` | Penalizes large errors |
| WAPE | `sum(abs(y - ŷ)) / sum(abs(y))` | Main relative metric |
| MAPE | `mean(abs((y - ŷ) / y))` | Omitted when any `y` is 0 |
| MASE | `MAE / MAE of seasonal naive in training` | Below 1 beats that baseline in scale |
| Bias | `mean(ŷ - y)` | Positive means over-forecasting |
| Coverage | Share of `y` inside the interval | Compare with the nominal level |

- Each horizon is evaluated separately. A horizon with too few test windows is labeled unvalidated:
  28 days of data cannot validate a 30-day forecast.
- Tests start on up to 24 days, from day 21 on, spread so that they do not all fall on one weekday.
  Horizons are 1, 7, 14, 30, 60 and 90 days.
- Evidence is *sufficient* with at least 5 tests of which 3 fit next to each other without sharing
  measurements, *limited* with fewer, and *none* without a test. Overlapping tests are not independent.
- The rule that chooses a model is in ADR 004. The error of the chosen model is slightly optimistic,
  because it was chosen on the same tests.
- Training windows are compared on the same test window. More history is not assumed to be better.
- An error is not a certainty. A WAPE of 3% does not mean the model is 97% right.

## Business events

`y(t) = β0 + β1·t + Σ γi·Di(t) + ε(t)`, where `D` is a pulse (temporary), step (permanent) or ramp
(growth change).

- Raw data is never changed. The effect is a term of the model, so no adjusted series is needed.
- `γ` of a past event is estimated in the same regression, if enough days with and without the event were
  measured: 1 for a pulse, 3 for a step, 7 for a ramp. Theil-Sen takes `γ` from the Huber fit. If growth
  and event cannot be told apart, the stated amount is used, and without one the forecast shows a note.
- Future events are added to the forecast with the stated amount. Past events are already in the data and
  are not added again.
- Naive models and exponential smoothing do not learn growth, so they use future events only.
- Capacity events change the number of workers, each with the capacity that a worker has today.
- In a backtest, events that had not started, all stated amounts and unknown ends are hidden.

### Suggested events

Growth and weekday effects are removed, then two filters run on daily means:

1. The Hampel filter flags days further than `k` scaled MADs from the rolling median. The usual `k = 3`
   flagged two to three ordinary days in 90, so `k = 4` is used, with one spread for the whole history.
2. Without those days, a change of level is a day where the median of the 7 days after differs from the
   7 days before by more than 4 MADs. A change back within 21 days makes it temporary.

Changes below 3% of the level are ignored. In the generated data, steps of 2 to 3% were not found, and single
days of ordinary usage were sometimes suggested. Suggestions are therefore never applied automatically.

## Application growth

A scenario next to the forecasts, never added to them (ADR 015). Code: `app/analytics/growth/`.

**Groups.** A manual mapping first, then the suffix rule: `payment-api-dev`, `-test`, `-uat`,
`-preprod` are one group `payment-api`; only the last suffix is removed (`my-dev-api-test` belongs to
`my-dev-api`). The first environment opens a group, later ones expand it, the last one closing closes it,
and a closed group that comes back is reopened, not new. A namespace with another UID is another life.

**Consumption of a group.** Container values are per replica. At each moment `t`:

    N_ns(t) = Σ_workloads Σ_containers value(t) × replicas(t)        (missing replicas: N_ns(t) missing)
    N_ns(H) = mean of N_ns(t) over the moments t of hour H where it is not missing
    G(H)    = Σ_ns N_ns(H), over the environments that exist at H     (one missing: G(H) missing)

An environment exists from its first to its last hour with a value in the period. `N_ns(H)` is stored
per hour when data is imported (table `namespace_hours`: the sum of the moment totals and their count,
so a bucket of several hours averages as Σ sums / Σ counts); `G` and its statistics are calculated in
the database from that table, with the same rules as `consumption.py`, which the tests use as the
reference. `G` is then summarised: mean, median, P90, P95 (linear interpolation), maximum,
samples and coverage = samples / hours of the period. Statistics of `G` are never sums of the
environments' statistics: peaks at different hours are not added. Pods are `Σ replicas` per workload,
never per container. Across groups each group weighs the same: the typical group is the mean (and
median) of the group means. Groups measured at zero and groups without data are counted apart.

**Scenario.** For a resource `r`, day `h` after the newest measurement, all in the unit of `r`:

    D_r(h) = D_r(0) + new(h) − closed(h) + expansion(h) + other(h) + Σ planned changes from their day

with `new(h) = h × groups a day × per group` for a flat profile, or, with an age profile `p(a)`,
`new(h) = groups a day × Σ_{a=0}^{h−1} p(min(a, last))`; `closed(h) = h × closures a day × per closed
group`; `expansion(h) = h × environments a day × per group / environments per group`. A month is
365.25 / 12 days. `per group` is a whole group with all its environments, so environments are not added
again. `D_r(0)` is the newest measured cluster total; capacity is the newest allocatable.

**Thresholds.** The first day with `round(D(h), 9) ≥ round(u × C(h), 9)`; with `C` constant it is
`ceil((u·C − D(0)) / slope)`. Already above at day 0: "already reached". Zero or negative net growth:
"not growing". Not within the horizon: "not within N days". Zero capacity: "no capacity". The
planning limit is `min(threshold × C, (1 − reserve) × C)`, the reserve taken once; the latest request
day is the planning day minus the lead time, negative meaning overdue. Groups that still fit, per
resource: `floor((limit − D(0)) / per group)`; the smallest one limits, and an unknown resource makes
the answer conditional. Usage (CPU in use, working set) is followed apart and never limits.

Example (test): 320 of 500 cores, 0.5 new groups a day, 4 cores each: 80 % on day 40, 100 % on day 90;
with 15 days to get a worker, ask by day 25.

## Namespace capacity

From creation times (`namespace_created`, ADR 016). Code: `app/analytics/growth/namespaces.py`; days
count from the newest inventory moment `T`, never from today.

**Lives.** One per namespace and creation time. A life has ended when `T − last seen ≥ one interval`.

**Rates.** For a window of `W` days and events `e` (creation times, or last-seen times of ended lives):

    start   = max(T − W days, source start)
    covered = (T − start) in days
    rate    = #{e : start < e ≤ T} / covered        (covered = 0: unknown)

Days without events count as zero. For openings the source starts at the oldest creation time, which
therefore never counts itself; for closings at the first inventory moment. A window is complete when
`covered = W`. Closings of an incomplete window count as zero in the projection, and the view says so.
A group opens with the earliest creation time of its environments.

**Per namespace.** For each existing namespace the mean of its concurrent total `N_ns(H)` over the
hours of the page's period, then the mean of these means: each namespace weighs the same, as groups do.
Namespaces without measurements are counted and left out.

**Room and date.** For resource `r` with capacity `C`, requested now `D(0)` and planning limit
`L = min(threshold × C, (1 − reserve) × C)`:

    fits_r = floor((L − D(0)) / per namespace_r)
    D(h)   = D(0) + h × (opened a day − closed a day) × per namespace_r

The fewest `fits_r` limits; a resource without a size makes the answer conditional. The planning day is
the first `h` with `D(h) ≥ L`, the full day the first with `D(h) ≥ C`, looked for up to 3650 days.

Example (test): 320 of 500 cores, limit 80 % = 400, 4/3 cores per namespace: 60 namespaces fit; 3 opened
in 90 days = 4/90 cores a day: the limit on day 1800, full beyond ten years.

## Remaining group capacity

ADR 017. Code: `app/analytics/growth/remaining.py`; tests with the acceptance example in
`tests/unit/test_remaining_capacity.py` and `tests/integration/test_remaining_capacity.py`.

- A group is mature when `now - min(creation time of its current namespaces) >= maturity_days`.
- `average[k, r]`: per mature group the mean of its hourly concurrent totals over the period, then the
  mean over groups (equal weight). Hours where an environment lacks a value are left out.
- `extra[k, r] = sum over young groups of max(0, average[k, r] - current[g, k, r])`.
- `budget[r] = allocatable[r] x (100 - safety_pct) / 100`;
  `remaining[k, r] = budget[r] - load[k, r] - extra[k, r]`;
  `fits[k, r] = floor(max(0, remaining[k, r]) / average[k, r])`.
- `groups[k] = min over r of fits[k, r]`; `namespaces[k] = round_half_up(groups[k] x mean members)`.
- k is request, usage or limit, r is CPU, memory or pods (pods the same for every k). No intermediate
  value is rounded. Example: allocatable 200 cores, 500 GiB, 2000 pods; 20 %; load 100, 260 GiB, 1000;
  extra 12, 24 GiB, 60; averages 4, 8 GiB, 20; 3.5 namespaces a group: 12, 14 and 27 groups, so
  12 groups (about 42 namespaces), limited by CPU; with 0 %, 22 groups (77).
- Assumptions: young groups grow to the mature average; the average of the period stands for the next
  groups; cluster totals, not node placement.

## EgressIP pools

All sets belong to one pool and one address family (ADR 015). Code: `app/analytics/growth/ippool.py`.

    U   = included ranges − excluded − reserved − given to other systems   (intervals, never expanded)
    A_t = U ∩ (requested ∪ assigned)            C = |U|      O_t = |A_t|      free = C − O_t
    given = |A_t − A_prev|      returned = |A_prev − A_t|     (complete snapshots only, U of today)
    net a day = (Σ given − Σ returned) / days between the first and the last complete snapshot
    threshold count = ceil(u × C)      days = ceil((threshold count − O_t) / net a day)

Requested but not assigned addresses stay taken. A node change is no allocation. Clusters sharing a
pool use the union of their newest snapshots. Snapshot flows are a lower bound: what came and went in
between is not seen. A later pool version changes `C` from its day, and the first day the taken
addresses reach the limit of that day is reported. The planning count is
`min(ceil(planning × C), C − ceil(reserve × C))`. A rate from groups, `(new groups × new addresses per
group + new addresses of existing groups − reclaimed) / days a month`, is shown next to the direct rate
and never added to it.

Example (test): `192.0.2.0/24` with `.10–.69` and `.60–.109` is 100 addresses, 90 without `.10–.19`;
70 taken, 18 given and 6 returned in 30 days: 0.4 a day, so 80 % in 5 days, 90 % in 28 and full in 50;
at 90 % and 14 days of lead time, ask by day 14.

## Rightsizing

One recommendation per container and replica, from the stored measurements of the last 28 days unless
another period is chosen. Usage is that of the busiest replica at each moment, because a request applies to
every replica. All thresholds are initial values.

| | CPU | Memory |
|---|---|---|
| Need | P95 usage, P99 in critical namespaces. The higher of the whole period and the last 7 days | Highest working set |
| Recommended request | Need x (1 + margin), rounded up. Margin 20% unless changed | The same |
| Increase | Need above the request, or no request | The same, or killed for lack of memory and the target is higher |
| Reduce | Target at most 90% of the request | The same |
| Not reduced when | Throttled: 5% of the time on average or 25% at P95 | Killed, leaking, or growing by more than 10% a month |
| No recommendation when | Daily use varies by more than 60% of its mean | Leaking between restarts |
| Limit | Raised by half when throttled. Never lowered | Raised by a quarter when killed. A lower limit (twice the highest usage) is shown, never exported |

- **Evidence:** at least 7 days and the minimum coverage of the cluster. A container that was silent for the
  last day counts as not running. Below 14 days the recommendation is flagged.
- **Throttled** containers show less usage than they need, so their percentiles are not trusted.
- **Autoscaled** containers are recognised by more than 2 changes of the replica count per week. A lower CPU
  request raises the utilization an autoscaler sees, and with it the number of replicas. Such a cut is high risk.
- **Risk** is about applying the change. Low: no warning. Medium: any warning. High: a CPU cut with
  autoscaling, or more memory for a killed container, whose real need was never measured.
- **Gain** = (request - recommendation) x average replicas. It is freed request capacity, not money, not
  physical CPU, and it does not remove a node by itself.
- A configured JVM heap is not visible to OPIP. A heap that is reserved but unused looks like usage.

## Validation against ground truth

Synthetic data has known growth, events and crossing dates. Tolerances are fixed in `TEST_PLAN.md`
before results are seen. Success on synthetic data does not prove performance on real clusters.

Measured on 2026-12-17 with seed 7, 180 days, one cluster per scenario, true growth 1.2 cores per day. An
event was registered with its dates only, not its size.

| Scenario | Model | Growth without events | With events |
|---|---|---|---|
| Permanent migration (+20%) | Linear | 1.65 | 1.20 |
| | Huber | 1.65 | 1.20 |
| | Theil-Sen | 1.54 | 1.20 |
| Three temporary peaks | Linear | 1.22 | 1.20 |
| | Huber, Theil-Sen | 1.20 | 1.20 |
| Slow growth that speeds up to 1.84 | All three | 1.76 to 1.78 | 1.75 to 1.78 |

WAPE of the automatically chosen models, over these clusters and the two example clusters with 90 days:

| Metric | 7 days ahead | 30 days ahead |
|---|---|---|
| CPU and memory request | 0.8 to 1.9% | 1.1 to 3.5% |
| Running pods | 0.5 to 1.2% | 1.3 to 2.0% |
| Memory working set | 1.6 to 3.1% | 2.0 to 4.2% |
| CPU usage | **4.5 to 10.0%** | **4.7 to 11.0%** |

The targets of 5% and 10% are met for everything except CPU usage.

- **Intervals were too narrow when something changes**, because the bootstrap assumes constant growth. They are
  widened since phase 6; the figures are below.
- **More history is not always better.** When growth had changed, models that learned from 28 or 60 days
  had 17 to 35% lower errors 30 days ahead than with 90 days.
- **Exponential smoothing stays.** It was the best choice one day ahead for most metrics of the example
  clusters. From 14 days on it lost clearly to trend models, because it has no trend.

### Intervals and errors in phase 6

Measured on 2026-12-17 with 120 independently generated clusters and 1,200 forecasts, with the automatic
model and no registered events. Each forecast was judged on measurements that came after it.

| Share of later measurements inside | 80% interval, before | Widened | 95% interval, before | Widened |
|---|---|---|---|---|
| All forecasts | 68% | 80% | 85% | 94% |
| 30 days ahead, 90 days of history | 59% | 72% | 80% | 90% |
| 30 days ahead, slow growth | 53% | 70% | | |
| 30 days ahead, rapid growth | 51% | 73% | | |
| Stable | 77% | 79% | | |
| Temporary peaks | 72% | 87% | | |

The widened intervals are right on average, but still too narrow 30 days ahead. A single cluster can do much worse: a
change that has never happened before cannot be learned from the past.

| WAPE of the same forecasts | 7 days ahead | 30 days ahead |
|---|---|---|
| CPU request, memory request | 0.9% | 1.5% |
| Running pods | 0.6% | 2.2% |
| Memory working set | 2.0% | 3.9% |
| CPU usage | **5.5%** | 7.8% |

Only CPU usage at 7 days misses its target (5%).

### Rightsizing

Measured on 2026-12-17 with seed 7, 100 containers per scenario, 28 days, margins of 20%. The table counts
containers by how they were generated.

| Scenario | Generated as | CPU | Memory |
|---|---|---|---|
| Over-provisioned | 86 too large | 86 reduced | 81 reduced, 5 without advice (leaking) |
| Under-provisioned | 50 too small | 50 increased | 46 increased, 1 kept, 3 without advice (leaking) |

- No container generated as too small was reduced, and no leaking container that was killed got less memory.
- Many containers generated as the right size get a higher CPU request as well: 12 of 14, 27 of 38 and 22 of 30
  (over-provisioned, under-provisioned, slow growth). The generator sizes them for average load; the rule uses the busy hours of the busiest replica.

Would the advice from days 1 to 28 have been enough on days 29 to 56? Reduced containers only, against the
highest hourly value of the busiest replica:

| Scenario, margin | CPU: containers ever above | CPU: worst share of time above | Memory: ever above |
|---|---|---|---|
| Over-provisioned, 10% | 73% | 1.1% | None |
| Over-provisioned, 20% | 31% | 0.3% | None |
| Slow growth, 10% | 85% | 1.4% | None |
| Slow growth, 20% | 21% | 0.5% | None |
| Either, 50% | None | 0% | None |

CPU above its request is allowed while the node has CPU to spare, so this is expected with P95. Generated usage
has few rare extremes; real containers will do worse.
