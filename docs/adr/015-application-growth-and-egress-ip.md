# ADR 015: Application groups, growth scenarios and EgressIP pools next to the forecasts

Status: accepted, 2026-12-22, slice 1 built. Asked for by the user (request file
`OPIP-Claude-Namespace-EgressIP.md`, kept outside Git): while real history is short, plan capacity
from application groups, their consumption and EgressIP allocation, without changing the forecasts.
Impact analysis and slices: `docs/application-growth.md`.

## Context

The trend models need 14 days of history, and their results stay unreliable for weeks after that. The
user plans capacity per application group: one application has up to four namespaces named
`<app>-dev`, `-test`, `-uat`, `-preprod`. EgressIP addresses come from limited blocks per network zone,
and a new block takes time to get. OPIP has no namespace inventory, no creation dates and no EgressIP
data; the collector sends only namespaces that follow the suffix rule.

## Decision

- **A scenario next to the forecasts, never inside them.** Stored forecast runs, their data-sufficiency
  rules, recommendations and imports are unchanged. The scenario is calculated on request, not stored,
  and its low, base and high band is never shown as a prediction interval. The existing trend already
  contains openings, so the two are never added.
- **Groups from names, corrected by hand.** Order: a manual mapping, then an application id the user
  allowed (planned with the inventory), then the suffix rule `-(dev|test|uat|preprod)$`; only the last
  suffix is removed. System namespaces stay out. Conflicts are listed, and the first claim by rule, then
  by name, wins. Mappings are stored per cluster (`app_group_mappings`) and audited.
- **Concurrent totals first, statistics afterwards.** A container value is per replica; a namespace
  total is `Σ value × running replicas` at the same moment, computed in the database. A moment where a
  value lacks its replica count is missing, not zero. Group totals add the environments that exist at
  that moment, averaged per hour; peaks of different hours are never added. Across groups each group
  weighs the same. Requests from `max` per container are approximate when replicas differ.
- **Observations are not creation.** The first running pod of a namespace in the metrics is shown as a
  first observation. What existed on the first day of the data is not counted as new. Creation dates,
  closings and lifecycles need the inventory of slice 2.
- **An active-active group of clusters is the verified pairing.** An application in both clusters of a
  group counts once as a business application; physical consumption stays per cluster. Clusters that
  are not grouped never merge by name.
- **EgressIP pools are configuration, versioned.** A pool has egress networks, included ranges,
  excluded, reserved and otherwise allocated addresses, planning and alarm thresholds, a reserve and a
  lead time. Address sets are intervals, so a /8 or an IPv6 block never fills memory. Nothing is taken
  off that is not listed (no automatic network, broadcast or gateway rule). A change of addresses is a
  new version with a start date; a future version plans an extension. Capacity changes are never read
  as addresses given or returned. Pools of one network zone may not overlap. A pool never mixes
  synthetic and real clusters, and is shown only to whoever may see all of its clusters.
- **Snapshots, not guesses.** EgressIP snapshots (requested in spec, assigned in status) are entered
  by hand or as an in-house CSV, one per cluster and moment; the same moment again replaces it.
  Incomplete snapshots are never read as releases. Flows are counted between complete snapshots and
  are a lower bound. A shared pool counts the union of its clusters. Without two complete snapshots
  there is no rate unless one is entered by hand. The direct rate and a rate from new groups are shown
  side by side, never added.
- **Day 0 is the newest measurement** (or snapshot), never today; stale data is labelled. The planning
  limit is the earlier of the threshold and the reserve, taken once. The latest request day is the
  planning day minus the lead time; a negative one is shown as overdue.
- **Permissions.** `growth.view` may be limited to namespaces (the second permission besides
  `optimization.view`): such a role sees only its namespaces, the result says `partial`, and CSV
  exports follow the same scope. The scenario needs `forecasts.view`, pools `capacity.view`, changing
  pools `network.manage`, and mappings `clusters.manage`; all of these are cluster-wide.

## Consequences

- Migration 0008 adds five tables and changes nothing stored. Deployment order is the usual one; the
  collector is not touched in slice 1.
- Slice 2 (planned): data contract 1.2 with optional, read-only, time-stamped inventory files for
  namespaces (UID, `creationTimestamp`) and EgressIP objects, each with its own success state, written
  by an optional collector step and by the synthetic generator on the same path. It needs read access to
  namespaces and `egressips.k8s.ovn.org` on the clusters, which has to be asked for.
- Slice 3 (planned): rates of openings and closings from complete histories, age profiles, namespace
  totals from the scheduler, and rolling backtests of the scenario against the models. Until then no
  automatic model choice and no confidence percentage come from the scenario.

## Addendum 2026-12-23: stored hourly namespace totals

The first version read the raw workload points of the whole period on every request. On the NONPROD
cluster that took longer than the 15 seconds the interface waits. Now:

- Each imported batch recalculates the concurrent total of every namespace for the hours it delivered
  and stores it in `namespace_hours` (sum of the moment totals and their count, first and last moment),
  in the same transaction as the points. Safe to repeat: whole hours are deleted and written again.
- Group totals and their statistics are calculated in the database from that table, with the rules of
  `consumption.py`, which stays as the reference of the tests. Only one row per group and metric reaches
  Python.
- Migration 0009 creates the table empty and marks datasets with workload data as pending; the data
  worker fills their earlier hours between jobs, one day at a time and newest first, so that the
  migration stays within the deadline of its Job. Until then the result names the time from which hours
  are complete, and the period starts there.
- The table costs disk: on real data far less than the points, because containers, workloads and the
  four moments of an hour become one row per namespace, metric and hour.
