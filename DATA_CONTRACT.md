# Data contract

**Version 1.2** (2026-12-24: namespace creation times, ADR 016; 1.1 2026-12-20: node roles, ADR 014; 1.0 implemented by the generator and the importer in phase 1). It is checked against real
OpenShift metrics in phase 7. In code: `backend/app/ingestion/contract.py` and `catalog.py`.

Every producer (synthetic generator, AWX) writes this format, and one importer reads it.

## Folder structure

```text
<import root>/<cluster_id>/
  metrics/YYYY/MM/DD/<batch_id>.<level>.jsonl.gz    level: cluster, node or workload
  manifests/<batch_id>.json                         file name equals batch_id
```

Inventory and event files are not part of version 1.0. A later minor version can add them.

- `cluster_id`: 1 to 63 characters, lowercase letters, digits and hyphens, starting and ending with a
  letter or digit. It must match the cluster configured in OPIP.
- `batch_id`: unique for each run, for example `20261217T100000Z-3f9a1c`. Never reused.
- The date folder is for people. The importer uses only the paths in the manifest.

## Metric record

One JSON object per line, UTF-8.

```json
{"schema_version":"1.0","cluster_id":"nonprod-01","timestamp":"2026-12-17T10:00:00Z","metric_name":"container_cpu_usage","value":0.42,"unit":"cores","labels":{"namespace":"example-app-test","workload_kind":"Deployment","workload_name":"api-gateway","container":"gateway"},"quality":"valid"}
```

| Field | Required | Rule |
|---|---|---|
| `schema_version` | yes | `MAJOR.MINOR` |
| `cluster_id` | yes | Same as the manifest and folder |
| `timestamp` | yes | RFC 3339 in UTC with `Z`, within the period of the file, not in the future |
| `metric_name` | yes | From the list below |
| `value` | yes | Finite number, not negative |
| `unit` | yes | The unit listed for the metric |
| `labels` | yes | May be empty for cluster metrics |
| `quality` | yes | `valid` or `suspect` |

**A missing measurement is an absent record.** Never write 0 or null for it.

## Units

CPU in `cores`, memory in `bytes`, quantities in `count`, proportions in `ratio` (0 to 1), points in
time in `seconds` (Unix time, whole seconds, since 1.2). The UI converts bytes to GiB. Counters are converted to rates or increases by the collector.

## Metrics

Names are OPIP's own. The Prometheus queries behind them are in `ansible/queries/openshift-4.yml`. They
were tested against a local Prometheus only and must be verified on a real cluster
(`docs/metric-validation.md`).

| Level | Metrics | Unit |
|---|---|---|
| Cluster | `cluster_cpu_allocatable`, `_request`, `_limit`, `_usage` | cores |
| Cluster | `cluster_memory_allocatable`, `_request`, `_limit`, `_working_set` | bytes |
| Cluster | `cluster_pods_running`, `_pending`, `_max` | count |
| Cluster | `cluster_workers_ready`, `_total`, `cluster_nodes_ready`, `_total`, `cluster_namespaces` | count |
| Node | `node_cpu_allocatable`, `_request`, `_usage` | cores |
| Node | `node_memory_allocatable`, `_request`, `_usage` | bytes |
| Node | `node_pods`, `node_pods_max`, `node_ready` | count |
| Workload | `container_cpu_request`, `_limit`, `_usage`, `_usage_max` | cores |
| Workload | `container_memory_request`, `_limit`, `_working_set`, `_working_set_max` | bytes |
| Workload | `container_cpu_throttled` | ratio |
| Workload | `container_restarts`, `container_oom_kills` (increase per interval, all replicas together) | count |
| Workload | `workload_replicas` | count |
| Workload | `namespace_created` (since 1.2): `metadata.creationTimestamp` of the namespace | seconds |

Required labels: `node` for node metrics; `namespace`, `workload_kind`, `workload_name` for workload
metrics, plus `container` for container metrics; `namespace_created` has `namespace` only. Node metrics
also carry `node_role` (since 1.1): `control-plane`, `infra`, `worker` or `other`, one per node, the first
that applies in that order. `worker` is a node with the worker role and no other role (since 1.2; before,
a worker with a role besides infra and control-plane was a worker too); a node with no role or another
role is `other`. When it is absent the node is a worker (files of version 1.0 had worker nodes only);
another value rejects the record.

- Cluster capacity covers worker pools that can run applications. Control-plane and infra nodes are
  excluded from every cluster metric except `cluster_nodes_ready` and `cluster_nodes_total`, which count
  every node for the health of the cluster. Node metrics cover every node; the sum of the `worker` nodes
  equals the cluster values.
- **Namespaces.** `namespace_created` lists every namespace in scope at each moment, empty ones included,
  so a namespace missing from a complete batch has been deleted. Its value is constant for one life of
  the namespace; a name created again has another value. OPIP keeps one lifecycle per namespace and
  creation time (ADR 016).
- Requests should follow the scheduler's effective request (init containers, pod overhead), not a
  plain sum of containers. The method is verified in phase 7.
- **Container values are per replica.** `_usage` and `_working_set` are the average over the replicas;
  `_usage_max` and `_working_set_max` are the replica with the highest value. Requests and limits are
  what one replica has. Multiply by `workload_replicas` for the total. Reason: recommendations are set
  per container, and an average alone would hide one overloaded replica.
- Requests of a cluster can exceed its capacity; the pods that do not fit are pending.
- A node that is not ready still has allocatable capacity, and reports no usage.

## Manifest

```json
{
  "schema_version": "1.0",
  "batch_id": "20261217T100000Z-3f9a1c",
  "cluster_id": "nonprod-01",
  "source": "ansible-awx",
  "dataset_id": null,
  "collection_started_at": "2026-12-17T10:00:00Z",
  "collection_finished_at": "2026-12-17T10:02:00Z",
  "status": "complete",
  "record_count": 1500,
  "files": [
    {"path": "metrics/2026/12/17/20261217T100000Z-3f9a1c.cluster.jsonl.gz", "level": "cluster",
     "sha256": "<hex>", "bytes": 48211, "record_count": 1500, "interval_seconds": 900,
     "period_start": "2026-12-17T09:00:00Z", "period_end": "2026-12-17T10:00:00Z"}
  ]
}
```

`source` is `synthetic` or `ansible-awx`. `dataset_id` is required for synthetic batches and null for
real ones. The importer rejects a batch whose source does not match the cluster's data source.

Every file states the interval between observations and its period, whose end is exclusive. Data
quality compares what arrived with these values, so state what should have been collected, not what
was found.

## Publishing

1. Write each data file with a `.tmp` suffix.
2. Close it and calculate its SHA-256.
3. Rename it to its final name on the same filesystem.
4. Write the manifest the same way, **last**.

The importer starts from manifests, so it never sees an unfinished batch.

## Import behavior

- Files are read only inside the import root, after resolving symlinks. Absolute paths and `..` in a manifest are rejected.
- Limits: 512 MiB compressed and 8 GiB decompressed per file, 64 KiB per line, 1 MiB per manifest.
- A checksum or record count mismatch rejects the batch.
- An invalid line is rejected and counted; valid lines are still imported. When more than 20% of the
  lines are invalid, the whole batch is rejected.
- Importing the same batch again changes nothing. A measurement is unique by dataset, cluster,
  metric, timestamp and labels. The first delivery wins; later ones count as duplicates.
- Different content under a `batch_id` that was already imported is rejected.
- One batch is one transaction: it is stored completely or not at all.
- A rejected batch is reported with its reason and does not stop other batches. It is tried again
  when a user starts the import, not by scheduled imports.

## Versioning

The importer accepts any minor version of a major version it knows and ignores unknown fields. It
rejects an unknown major version.

## Inventory

**Built in 1.2:** namespace creation times as the metric `namespace_created` (ADR 016). OpenShift's
kube-state-metrics drops `kube_namespace_created`, so the AWX collector reads `metadata.creationTimestamp`
from the API server with its token (get on namespaces, which `cluster-monitoring-view` grants; no new
permission) and writes it at the moments the namespace existed (`kube_namespace_status_phase`).

**Planned:** UID, phase and deletion time of namespaces, and EgressIP objects with UID,
`spec.egressIPs`, `status.items[].egressIP` and node, as optional inventory files that record their own
success apart from the metrics. They need read permissions on the clusters (`namespaces`,
`egressips.k8s.ovn.org`). Files of 1.0 to 1.2 keep importing unchanged. Until then EgressIP snapshots are entered in OPIP by hand or as a CSV
(`cluster_id,taken_at,address,state,node`, state `requested` or `assigned`), which is not part of this
contract.

## Ground truth

The generator stores true growth, events and anomalies outside the import root. They are used for
validation only and are never imported as metrics.

## AWX (phase 7)

One shared playbook (`ansible/collect.yml`), one job template per cluster. It writes to
`/mnt/opip/<cluster_id>/` by default. Each batch covers one period of an hour, with `source:
ansible-awx` and `dataset_id: null`; a run publishes every period that is missing, so a backfill is
the same format with older timestamps. Batch IDs start with the period, for example
`20261210T010000Z-764b87`. Files are never rewritten; a period that is collected again gets a new
batch ID and its values count as duplicates. Details: `ansible/README.md`, ADR 011.
