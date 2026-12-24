# Application growth and EgressIP planning: impact analysis and plan

Written 2026-12-22 for the request "application group growth and EgressIP capacity planning". The
request brings this work forward into phase 7, on local and synthetic data only. Decisions are in ADR 015;
formulas are in `STATISTICAL_MODELS.md`, "Application growth" and "EgressIP pools".

## Starting point (verified)

- `main` at `0968b47`, data contract 1.1, latest migration `0007`. NONPROD runs 0.8.0 with schema `0006`;
  it is not the same as `main`.
- The collector keeps only namespaces that match `opip_namespace_include` (`-(dev|test|uat|preprod)$` on
  NONPROD) and drops `opip_namespace_exclude` (system namespaces). **OPIP therefore never sees
  namespaces outside the rule today.** Unmatched namespaces can only be listed once the namespace
  inventory exists (slice 2).
- Workload metrics are per replica (`DATA_CONTRACT.md`): `container_cpu_usage` and
  `container_memory_working_set` are averages over the running replicas; requests are `max` over the
  running pods of a container. A namespace total is `Σ value × workload_replicas`. For requests this is
  exact only when all replicas have the same configuration; it is shown as approximate.
- No namespace creation time, no lifecycle and no EgressIP data exist in OPIP. The first time a
  namespace appears in the metrics is a **first observation**, never its creation or allocation.

## What is reused and what is new

| Area | Reused | New |
|---|---|---|
| Storage | `metric_series`, `workload_metrics`, active datasets, synthetic/real separation | Tables for name mappings, IP pools (versioned) and IP snapshots |
| Calculations | Capacity thresholds (`clusters.*_warning_pct`, `headroom_pct`), quantiles from `analytics/averages` | `app/analytics/growth/`: grouping, concurrent totals, scenario projection, IP sets, rates |
| Forecasts | Stored forecast runs are read, never changed; their trend rules stay as they are | A scenario projection shown next to them, never added to them |
| Access | `Require`, scopes, `in_scope`, audit events | Permissions `growth.view` (may be limited to namespaces) and `network.manage` |
| Jobs | Worker queue | Not needed in slice 1: the calculations read at most a few thousand rows |
| UI | Page, Panel, Table, Chart, i18n, format | "Application growth" tab under Capacity forecast; "EgressIP pools" under Settings |

No new service, no change to stored forecasts, recommendations or imports.

## Slices

1. **Slice 1 (built first):** application groups from the existing workload history; their concurrent
   consumption; a manual growth scenario (low, base, high) against the latest measured capacity; EgressIP
   pools defined by hand with manual snapshots; the decision table (thresholds 70/80/90/100 %, latest
   request date, groups that still fit, first bottleneck). Every result names its source.
2. **Slice 2: inventory.** Namespaces built on 2026-12-24 in another form (ADR 016): creation times as
   the metric `namespace_created` from kube-state-metrics, without new permissions, with lifecycles,
   opening and closing rates and the room for more namespaces. Still planned as written here: UID, phase,
   deletion time and EgressIP objects.
   As first planned: Data contract 1.2 with optional, read-only, time-stamped inventory files
   (namespaces with UID and `creationTimestamp`, EgressIP objects with `spec.egressIPs` and
   `status.items`), each with its own success state. Collector step behind a switch, the importer,
   namespace lifecycles from complete snapshots, the synthetic generator on the same path. Needs new
   read permissions on the clusters (`namespaces` list, `egressips.k8s.ovn.org` list): to be asked for.
3. **Slice 3: automatic rates and validation.** Opening and closing rates from complete histories, age
   profiles, namespace totals from the scheduler (new collector queries), rolling backtests of the
   scenario against the existing models once enough history exists.

Slices 2 and 3 are planned; nothing in the interface claims them before they exist.

## Data available per question

| Question | Slice 1 | Later |
|---|---|---|
| New groups a month | Entered by hand; or the first observations in the metrics, labelled as such | Creation times from the inventory (slice 2) |
| Environments added to groups | First observation of each environment in the metrics | Lifecycles (slice 2) |
| Consumption of a group | Measured: concurrent sum of its namespaces, then statistics | Scheduler totals (slice 3) |
| Consumption by age | "Unknown" without measured samples at that age | Age profile (slice 3) |
| Threshold dates | Scenario from the latest measurement | Compared with the models by backtest (slice 3) |
| EgressIP | Pools and snapshots entered by hand | Collector inventory (slice 2) |

## Test plan

The acceptance cases of the request are written as tests before the code:

- `tests/unit/test_growth_grouping.py`: suffix rule, manual mappings first, conflicts, system namespaces,
  four or two environments one group, a later UAT is no new group, `my-dev-api-test`, a reopened name with
  another UID, an environment closed and reopened, a pair of clusters counted once.
- `tests/unit/test_growth_consumption.py`: 2 × 0.4 + 3 × 0.2 = 1.4 cores; peaks at different hours are
  not added; a missing sample lowers coverage instead of counting as zero; equal weight per group.
- `tests/unit/test_growth_projection.py`: 320 of 500 cores, 0.5 groups a day, 4 cores each: 80 % in 40
  days, 100 % in 90 days, latest request after 25 days with 15 days lead time; already exceeded, not
  growing, zero capacity, beyond the horizon, changing capacity, groups that fit, no double counting.
- `tests/unit/test_ip_pools.py`: 192.0.2.0/24 with .10–.69 and .60–.109 is 100 addresses, 90 without
  .10–.19; 70 used, 18 given and 6 returned in 30 days: 0.4 a day, 5 / 28 / 50 days to 80 / 90 / 100 %,
  latest request after 14 days at 90 % and 14 days lead time; shared addresses, a node change, spec
  against status, conflicts with reservations, incomplete and single snapshots, a pool that grows, IPv6.
- Integration tests for the API: groups from imported workload history, a namespace-limited user who
  sees only their namespaces and a partial label, scenarios, pools and snapshots, the migration test.
- Frontend tests for the new tab and the pool editor.

## Order of deployment (when approved)

Backwards compatible: slice 1 only adds tables and routes. Deploy OPIP (migration `0008`) like any other
release; nothing changes in the collector. Slice 2 will need OPIP first, then the collector, as in ADR 014.

## Risks

- Groups found from names can be wrong; manual mappings correct them, and conflicts are shown.
- Request totals from `max × replicas` overstate workloads whose replicas differ.
- A scenario is an assumption, not a forecast; its band is never shown as a prediction interval.
- Short history: no automatic model choice and no confidence percentage until backtests exist.
