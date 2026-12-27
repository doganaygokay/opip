# ADR 017: Remaining group capacity with room for young groups

Date: 2026-12-27. Status: accepted (asked for by the user).

## Context

Planning needs one number per cluster: how many more application groups, and roughly how many
namespaces, fit. A team often needs weeks for the first deployment of a new group, so young groups use
little and would pull an average down; when they deploy, they need the capacity anyway. The capacity
table of the Clusters page is where the number is wanted.

## Decision

- **Mature and young by creation time.** A group opens with the earliest `creationTimestamp` of its
  current namespaces (ADR 016), never when OPIP first saw it. It is mature when it is at least
  `maturity_days` (default 30) old at the moment of calculation, in UTC; its members get no age filter
  of their own. Groups without any creation time are counted apart; their load stays in the cluster
  total.
- **Reference profile.** For CPU, memory (request, usage, limit) and pods: the time-weighted mean of each
  mature group's concurrent total over the last `window_days` (default 30), from the hourly totals of
  ADR 015 (`group_statistics`, so hours where an environment lacks a value are left out, never zero),
  then the plain mean over the groups: each group weighs the same. Namespaces per group: the mean of
  the mature groups' current member counts.
- **Extra demand.** Each young group alone: `max(0, average - current)`, added up. The current values and
  the cluster load come from the same hour, the newest with namespace totals. A namespace that exists
  (inventory) and runs no pod counts as a measured zero; a missing usage value is missing.
- **Remaining.** `budget = allocatable x (100 - safety_pct) / 100` (default 20 %),
  `remaining = budget - load - extra`, `fits = floor(max(0, remaining) / average)`, groups = minimum over
  CPU, memory and pods, namespaces = groups x namespaces per group, rounded half up. The load is the
  whole cluster, system workloads included, so nothing is subtracted twice.
- **Three kinds, never mixed.** Request, usage and limit each use their own load, averages and extra.
  Limit is labelled a hypothetical case. A group with a running container without a CPU or memory limit
  has an unknown limit: it leaves the limit reference, and a young one leaves the limit result without
  a number.
- **No number without the data.** A missing measurement, no mature group, or a zero average gives
  "insufficient data" for that kind, with the reasons; the other kinds keep their numbers.
- **Calculated on request** (`GET /growth/clusters/{id}/remaining`), nothing stored, no migration: the
  data exists since ADR 015 and 016. A role limited to namespaces gets no number, as a partial reference
  would mislead.

## Consequences

- The result is a planning estimate from cluster totals, not a promise that pods fit on a node.
- Until creation times are collected (ADR 016 addendum), every group is unknown and there is no number.
- Limit definition is judged at the newest hour; a limit removed earlier in the period is not seen.
- About 3 s per cluster on the local synthetic data; the column calls it once per cluster.

## Addendum, 2026-12-27: active-active groups

The clusters of an active-active group each run every application, so a new group needs room in all of
them. The capacity table adds a "Whole group" row: the lowest result of the chosen calculation (Request,
Usage or Limit) among the group's clusters, with the clusters that give it. It is not a sum. If one
cluster has no number, the group has none either, because any other number could be too high. The
backend is unchanged; the row combines the results per cluster (`groupLowest` in
`frontend/src/utils/remaining.ts`).
