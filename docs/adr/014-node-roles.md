# ADR 014: Every node with its role; capacity stays with the worker nodes

Status: accepted, 2026-12-20. Asked for by the user after comparing OPIP with the OpenShift Console:
capacity is to count worker nodes only, as before, but the health and state of a cluster must
include its other nodes too.

## Context

Until version 1.0 of the data contract, cluster and node metrics covered worker nodes only: the
nodes with the worker role and neither infra nor control-plane (`{workers}` in
`ansible/queries/openshift-4.yml`). Control-plane and infra nodes were invisible, so a master that
was not ready, or a full infra node, did not show in OPIP at all. Their capacity must still not be
counted: applications cannot run there (decided 2026-12-18).

## Decision

- **Cluster metrics keep their meaning.** Capacity, requests, usage, pods and `cluster_workers_*` cover
  worker nodes only; forecasts, thresholds and the worker-node calculation are unchanged.
- **Two new cluster metrics for health:** `cluster_nodes_total` and `cluster_nodes_ready`, over every
  node of every role.
- **Node metrics cover every node**, each with a new label `node_role`: `control-plane`, `infra`,
  `worker` or `other`. A node gets exactly one role, the first that applies in that order, because
  OpenShift nodes often carry two (infra nodes are labelled worker too). `worker` means the same as
  `{workers}`, so the sum of the worker nodes equals the cluster values.
- **The role is part of the series identity** (column `node_role` of `metric_series`, migration
  0007). A node that changes its role starts a new series; the node list shows the newest role, and
  the history of a node joins both. This keeps the importer's rule "labels are the identity" and
  needs no second table.
- **Data contract 1.1.** `node_role` is optional; when it is absent the node is a worker, because
  files of version 1.0 had worker nodes only. The migration marks every stored node series as
  worker for the same reason. An unknown role rejects the record.
- **Data quality** counts every cluster metric from its own first measurement, so the new metrics
  do not count the history before they were collected as missing.

## Addendum 2026-12-24: the worker role alone

Asked for by the user: a node that carries any role besides worker is not a worker. `{workers}` was
"worker, but not infra or control-plane"; it is now "worker and no other role" (`kube_node_role{role!=
"worker"}` excludes the node). `node_role` follows it: such a node becomes `other` unless it is
control-plane or infra. Capacity, requests, usage and pods of the cluster lose nodes with a team's or a
storage role, if a cluster has them. The change starts with the collector update: from then on those
nodes are new series with the role `other`, and the cluster totals step down once. Stored history is not
rewritten. A business event at that day keeps the trend models from reading the step as a decline.

## Consequences

- The collector's queries file and module must be updated in the company's Ansible repository
  after OPIP is upgraded. An older OPIP ignores `node_role` and stores the other nodes as workers,
  and it refuses the two new metrics as unknown (not enough to reject a batch). So upgrade OPIP first.
- About 50% more node records on a cluster with a few control-plane and infra nodes; node records are
  a small part of the total (workloads dominate).
- Usage of a node still counts its containers only, as before. The Console's node list shows the whole
  machine (system services, kernel), so it is higher; that difference is expected (checked by the user,
  2026-12-20).
