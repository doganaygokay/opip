# ADR 016: Namespace lifecycles from kube-state-metrics, and the room for more namespaces

Status: accepted, 2026-12-24. Asked for by the user: every namespace's lifetime is known on the cluster;
collect it, project how fast namespaces arrive, and calculate how many more namespaces fit. Slice 2 of
ADR 015, for namespaces only.

## Context

Slice 1 (ADR 015) had no creation dates: a namespace appeared when its first pod was measured, so the
rate of new namespaces could only be typed in. ADR 015 planned separate inventory files that read
namespaces through the API, which needs a new permission on every cluster. kube-state-metrics, which the
collector already reads through Thanos, has `kube_namespace_created`: the creation time of every
namespace, empty ones included.

## Decision

- **A metric, not an inventory file.** `namespace_created` (level workload, label `namespace`, unit
  `seconds`, data contract 1.2) is the Unix time of `metadata.creationTimestamp`, collected every
  15 minutes with the workloads. No new permission, no new file type, and data quality, retention and
  datasets work as for every metric. The cost is one point per namespace and interval, under 1 % of the
  workload points of a cluster.
- **The namespace list includes empty namespaces.** The collector's `namespaces` query adds
  `kube_namespace_created` to `kube_pod_info`, so a namespace without pods is listed and its creation time
  collected. Include and exclude rules apply as before.
- **Lifecycles are stored apart.** Each import adds what it saw to `namespace_lifecycles` (migration
  0010): one row per dataset, cluster, namespace and creation time, with the first and last moment seen.
  A name created again has another creation time and so another life; kube-state-metrics gives no UID,
  so (name, creation time) stands for it. A life whose last moment is at least one interval older than
  the newest moment has ended: every batch lists all namespaces in scope. Safe to repeat.
- **Rates.** Openings per window (30, 90, 180, 365 days, from the newest moment) are counted from the
  creation times of all known lives; the oldest one starts the known history, so a window longer than
  it is covered only in part and says so. Namespaces deleted before the inventory began are unknown: the
  rate describes the namespaces that exist, not the full history. Closings count only while the inventory
  runs; for a window longer than that they count as zero, and the view says so. Groups open with the
  earliest creation time of their environments.
- **Room.** Per resource (CPU and memory request, pods) of the worker nodes: namespaces that fit below the
  planning limit = `floor((limit − requested now) / per namespace)`, where per namespace is the mean over
  existing namespaces of each one's mean concurrent total in the period. Namespaces without measurements
  are left out of the mean and counted, never zero. The day the limit is reached comes from the projection
  of ADR 015 with openings and closings a day, up to ten years ahead. Without an inventory the namespaces
  seen in the metrics stand for those that exist; the count is shown, no date.
- **Worker nodes.** With this change `{workers}` means the worker role and no other (ADR 014 addendum).

## Consequences

- OPIP first, then the collector, as in ADR 014. An older OPIP refuses `namespace_created` as an unknown
  metric (not enough to reject a batch), so its creation times are lost for those batches only; the next
  batch brings the same values again.
- The opening rate is biased by survivorship until the inventory has run for the window chosen. The
  creation times of empty and later deleted namespaces make it closer to the truth than first
  observations were.
- A new namespace is assumed to use what an existing one uses on average. A profile by age is planned
  (ADR 015, slice 3).
- UID, phase and deletion time, and EgressIP objects, stay planned: they need API permissions.

## Addendum, 2026-12-25: creation times from the API server

On the NONPROD cluster `count(kube_namespace_created)` returned no data: the kube-state-metrics of
OpenShift's monitoring stack runs with the metric denylist `^kube_.+_created$` (cluster-monitoring-operator,
`assets/kube-state-metrics/deployment.yaml`). The assumption above was wrong.

- The metric `namespace_created` and everything in OPIP stay as they are. Only the collector changes.
- Its query is `kube_namespace_status_phase` (not denied), which says when a namespace existed. The
  collector replaces the value with `metadata.creationTimestamp` from `GET /api/v1/namespaces/<name>` on
  the API server, with the token it already has: the ClusterRole `cluster-monitoring-view` grants get on
  namespaces (not list), and the names come from Thanos. Still no new permission.
- The answers are kept in `.namespaces.json` of the cluster folder and asked again after a day, so the
  API server gets one request per namespace a day. Points before the creation time are left out, so a
  name created again does not lend its new time to the earlier namespace.
- A missing or refusing API server never stops collection: the creation times are left out and the
  summary says why. Deleted namespaces have no creation time in a backfill (the API answers 404).
- The namespace list adds `kube_namespace_status_phase` instead of `kube_namespace_created`, so empty
  namespaces are listed again.
