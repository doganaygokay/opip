# Collecting OpenShift metrics with AWX

One playbook for all clusters. Each cluster has its own AWX job template, so a failing cluster never
stops the others. Every run reads the Thanos Querier of its cluster and writes files in OPIP's format
(`DATA_CONTRACT.md`) into the shared folder, by default `/mnt/opip/<cluster_id>/`. OPIP imports them
from there.

It follows the structure the team already uses to read Thanos: one inventory host per cluster with
`url` and the token `get_cluster_resources_sa`, work done on the bastion, and workload queries asked
per group of namespaces because a query over all namespaces times out (504).

**Status:** tested only against a local Prometheus with made-up data (see Testing). The queries are
not yet verified on a real cluster. Do the check in step 4 before relying on the numbers.

| File | Purpose |
|---|---|
| `collect.yml` | The playbook: runs the role for the clusters in `opip_clusters` |
| `roles/opip_collect/library/opip_collect.py` | Module that queries, converts and publishes. Python standard library only |
| `roles/opip_collect/defaults/main.yml` | All variables with their defaults |
| `roles/opip_collect/tasks/main.yml` | Checks the settings, runs the module on the bastion, prints a summary |
| `queries/openshift-4.yml` | PromQL behind every OPIP metric, for OpenShift 4.18 and 4.20 |
| `examples/inventory.yml` | Inventory in the shape of the existing one (only for the local test) |
| `examples/job-template-nonprod-01.yml` | Extra variables of one job template: every OPIP setting |
| `awx/service-account.yml`, `awx/credential-type.yml` | Optional: a separate read-only account (see Token) |

## What it needs

- The inventory host of each cluster with `url` (the API address) and `get_cluster_resources_sa`
  (a token that can read the cluster monitoring). The existing inventory already has both.
- `opip_output_host` (in the job template): the bastion where `/mnt/opip` is mounted, reachable from AWX with the machine
  credential already used there. The module runs on it, so it needs Python 3 (tested
  with 3.9 and 3.13) and HTTPS access to the Thanos route of the cluster. No `oc`, no `curl`, no
  extra packages.
- `ansible-core` in the execution environment. Tested with 2.21; no collections are used.

Folders are created with mode 755 and files with 644, also when become runs with umask 077, so
another user on the bastion can copy them to OPIP.

By default the module refuses to write when `opip_output_root` is no mount point, so the files never
stay on the bastion's own disk when `/mnt` is not mounted.

## How the cluster is found

| What | Where it comes from |
|---|---|
| Cluster ID in OPIP | the inventory host name, or `opip_cluster_id` |
| Thanos address | derived from `url`: `https://api.<domain>:6443` becomes `https://thanos-querier-openshift-monitoring.apps.<domain>`. Set `opip_thanos_url` when the route is on another domain (`oc get route thanos-querier -n openshift-monitoring`) |
| Token | `get_cluster_resources_sa`, or `opip_thanos_token` |

The token is sent only to Thanos, as `Authorization: Bearer`, and is never logged. No `oc login` is
needed.

## Setting up

1. **Inventory**: nothing to add. The playbook needs only what the existing inventory holds: one host
   per cluster with `url` and `get_cluster_resources_sa`. All OPIP settings go into the job template
   (step 3). The cluster host names must be the IDs used in OPIP (lowercase); otherwise set
   `opip_cluster_id` in the job template.
2. **Certificate** (see TLS): put the CA of the routes on each bastion once, and set
   `opip_thanos_ca_file` to its path.
3. **Job template** per cluster, for example `OPIP-COLLECT-NONPROD-01`:
   - Playbook `ansible/collect.yml`, the existing inventory and machine credential.
   - Extra variables, as in `examples/job-template-nonprod-01.yml`: `opip_clusters` (the inventory
     host of the cluster), `opip_output_host` (the bastion), `opip_become: true`,
     `opip_namespace_include: '-(dev|test|uat|preprod)$'` and `opip_thanos_ca_file`. Extra variables
     override everything else, so the inventory stays untouched. `opip_clusters` is a host or group
     pattern; without it the playbook runs for the group `opip_clusters`. Several clusters in one job:
     `opip_clusters: cluster-a,cluster-b` (no spaces). They run at the same time, each with its own
     host variables, folder and lock; a failure of one marks the job failed but does not stop the other.
     Clusters that need different settings get their own job template.
   - Leave "Concurrent jobs" off. The module also locks the folder of its cluster.
4. **Check** before the first collection: launch with `opip_mode: check`. It runs every query once,
   writes nothing, and lists for each metric the number of series, their total, and the namespaces it
   would collect. `without_data` must be empty. Compare the totals as described under Verifying.
5. **Schedule** every 15 minutes. The first runs collect the history (backfill), later runs only the
   newest hour.
6. **Copy** `/mnt/opip/<cluster_id>/` to this computer into `data\incoming\<cluster_id>\` and add the
   folder as a local source of the cluster in OPIP. Copying again only adds new files; OPIP imports
   only batches it has not seen.

## Namespaces

Workload metrics (level `workload`) are queried for groups of `opip_namespaces_per_query` (20)
namespaces at a time. The namespaces are those that had pods or existed in the period, empty ones
included (`kube_namespace_status_phase`). When Thanos does not
answer a group in time, the group is halved and asked again, down to one namespace; `split_queries`
in the summary counts how often. If a single namespace still times out, the period is not published
and the next run tries again. Lower `opip_namespaces_per_query` when splits are frequent.

| Variable | Default | Meaning |
|---|---|---|
| `opip_namespace_include` | empty (all) | Regular expression a namespace must match, e.g. `-(dev\|test\|uat\|preprod)$` |
| `opip_namespace_exclude` | `^(openshift\|kube)(-.*)?$\|^default$` | Regular expression of namespaces left out |

Cluster and node levels always cover all namespaces: capacity, requests and usage of a node include
the platform pods running on it. Only the workload list is filtered.

## TLS

The existing tasks use `curl -k`, which accepts any certificate. The module checks certificates by
default. Two ways to make that work:

- **Recommended**: save the CA of the default ingress once on the bastion, for example with
  `oc get configmap default-ingress-cert -n openshift-config-managed -o jsonpath='{.data.ca-bundle\.crt}' > /etc/pki/opip/<cluster>.crt`,
  and set `opip_thanos_ca_file` to that path (per host in the inventory).
- If the bastion already trusts the company CA that signed the routes, nothing is needed.

`opip_validate_certs: false` switches the check off like `-k`. Then the token can be read by anyone
who can intercept the connection; use it only until the CA file is in place.

## Token

The playbook uses the token that already exists (`get_cluster_resources_sa`). If that account may
read more than metrics, a separate account limited to `cluster-monitoring-view` is safer:
`awx/service-account.yml` creates it (`oc apply -f`, then
`oc create token opip-collector -n opip-collector --duration=8760h`), and `awx/credential-type.yml`
is an AWX credential type that passes it as `opip_thanos_token`. Both are optional and need approval
on the cluster. A refused token (401, 403) stops the run with a message naming the role.

## How a run works

- The time is cut into periods of `opip_batch_minutes` (60). A period is collected once it is over and
  `opip_delay_minutes` (10) have passed, so late scrapes are included.
- The run looks at the manifests in its folder and collects every period of the last
  `opip_lookback_days` (14) that is missing: newest first, so data stays current, then the oldest,
  which leave Prometheus first. At most `opip_max_batches` (48) per run; the rest follows in the next
  runs. The same template therefore does the backfill, the regular collection and the repair of gaps.
- Each period becomes one batch: a file per level (cluster, node, workload) and a manifest. Everything is
  queried first; files are written under a temporary name, renamed, and the manifest comes last. A failed
  query leaves nothing behind and the period is tried again in the next run.
- Missing values are left out, never written as zero. Values that cannot be used (no labels,
  not a number, negative) are counted in the result under `dropped`.
- Thanos is asked for deduplicated, complete answers (`dedup=true`, `partial_response=false`). Errors
  from the network, 429 and 5xx are retried with exponential backoff (`opip_backoff_seconds`, doubled
  each time, `opip_retries` times; a group of several namespaces is retried once, then split). A wrong
  query (400) and a refused token (401, 403) stop the run at once with the reason.

An explicit backfill of an older period: launch with `opip_since` and `opip_until`
(`2026-12-01T00:00:00Z`, end exclusive). Prometheus in OpenShift keeps about 15 days by default, so the
first collection should start soon after approval.

## Variables

All in `roles/opip_collect/defaults/main.yml`. Besides the namespace and TLS variables above:

| Variable | Default | Meaning |
|---|---|---|
| `opip_clusters` | `opip_clusters` | Hosts or group the job runs for |
| `opip_mode` | `collect` | `check` only reports what the queries return |
| `opip_cluster_id` | inventory host name | Cluster ID in OPIP |
| `opip_api_url`, `opip_thanos_url` | `url`, empty | Where Thanos is (see above) |
| `opip_thanos_token` | `get_cluster_resources_sa` | Bearer token |
| `opip_output_host` | `localhost` | Host with the shared folder, the bastion |
| `opip_become` | `false` | Run the module with become on that host |
| `opip_output_root` | `/mnt/opip` | Shared folder; the cluster folder is below it |
| `opip_require_mount` | `true` | Refuse a folder that is no mount point |
| `opip_levels` | cluster, node, workload | Levels to collect |
| `opip_queries_file` | `queries/openshift-4.yml` | Another file for other OpenShift versions |
| `opip_batch_minutes` | 60 | Length of a period |
| `opip_lookback_days` | 14 | How far back gaps are filled |
| `opip_max_batches` | 48 | Periods per run |
| `opip_since`, `opip_until` | empty | Explicit backfill |
| `opip_delay_minutes` | 10 | Newest minutes that are not collected yet |
| `opip_timeout`, `opip_retries`, `opip_backoff_seconds` | 120, 3, 5 | Per query |

## Metrics

`queries/openshift-4.yml` defines every OPIP metric. Choices that matter:

- **Capacity** counts worker nodes with the worker role and no other role (`{workers}`): the
  applications run only there. A worker that also carries infra, control-plane or any other role
  (storage, a team's pool) is left out and gets the role `other` unless it is control-plane or infra. Requests, usage and pod counts of the cluster are those of pods on
  these nodes.
- **Requests and limits** of the cluster and nodes are those of the scheduler (`kube_pod_resource_request`),
  which include init containers and pod overhead.
- **Usage** is the container CPU rate and the working set of the containers, without pod cgroups.
- **Workloads** come from the recording rule `namespace_workload_pod:kube_pod_owner:relabel`, which
  resolves ReplicaSets to their Deployment. Container values are per replica; restarts and OOM kills are
  added up over the replicas. OOM kills are restarts whose last reason was OOMKilled, an approximation.
- **Throttling** exists only for containers with a CPU limit.
- **Namespace creation times** (`namespace_created`): the Unix time of `metadata.creationTimestamp`, for
  every namespace in scope, empty ones included. OPIP builds the namespace lifecycles from them (ADR 016).
  OpenShift's kube-state-metrics drops `kube_namespace_created` (metric denylist `^kube_.+_created$`), so
  the query (`kube_namespace_status_phase`) only says when a namespace existed, and the module reads the
  time from the API server at `opip_api_url` (`from_api: creation_time`): one
  `GET /api/v1/namespaces/<name>` with the same token, which `cluster-monitoring-view` allows (get, not
  list; the names come from Thanos). The answers are kept in `<cluster folder>/.namespaces.json` and asked
  again after a day, so a namespace created again under its name gets its new time. Points before the
  creation time are left out. If the API server cannot be reached or refuses, the run goes on without
  creation times and says why (`creation_times.problem` in the summary, and a warning). The certificate
  of the API server usually has another CA than the Thanos route: set `opip_api_ca_file`.
  Check the permission once: `oc auth can-i get namespaces --as=system:serviceaccount:<project>:<account>`.

`{ns}` in a query marks where the namespace matcher goes. A metric can be switched off with
`enabled: false`; OPIP then shows it as missing.

## Verifying against the OpenShift Console

Required before the data is used (phase 7). Run `opip_mode: check` with `opip_until` set to a full
hour, and compare at that time:

| OPIP metric | Compare with | Tolerance |
|---|---|---|
| `cluster_cpu_allocatable`, `cluster_memory_allocatable`, `cluster_pods_max` | Sum of the worker nodes in Compute > Nodes, or `oc describe node` | Equal |
| `node_cpu_request`, `node_memory_request` | "Allocated resources" in `oc describe node <worker>` | 1% |
| `cluster_cpu_request`, `cluster_memory_request` | Sum of the same over all workers | 1% |
| `cluster_workers_total`, `cluster_workers_ready`, `cluster_pods_running`, `cluster_pods_pending` | `oc get nodes`, `oc get pods -A --field-selector=status.phase=Running` (on workers) | Equal, unless something changed in between |
| `cluster_nodes_total`, `cluster_nodes_ready`, the role of each node | `oc get nodes` (all roles; a node with two roles gets the first of control-plane, infra; a worker with any other role is `other`) | Equal |
| `namespace_created` of a few namespaces | `oc get namespace <name> -o jsonpath='{.metadata.creationTimestamp}'` | Equal, to the second |
| `node_cpu_usage`, `node_memory_usage` | Not the node list of the Console: it shows the whole machine (system services, kernel), OPIP its containers. Compare with `sum(rate(container_cpu_usage_seconds_total{node="<node>",id="/kubepods.slice"}[5m]))` | 5% |
| `cluster_cpu_usage`, `cluster_memory_working_set` | Observe > Dashboards > Kubernetes / Compute Resources / Cluster | 5%: the console uses other rate windows |
| A few containers: `container_cpu_request`, `container_memory_working_set` | The pod in Workloads > Pods, Metrics tab | Request equal, usage 5% |

Write the result into `docs/metric-validation.md` (template there). If a value differs, the query is
wrong for this cluster: correct `queries/openshift-4.yml` and check again.

## Size

For 1,000 containers about 55,000 records an hour (calculated: 13 container metrics, 4 values an hour).
A period needs 25 cluster and node queries, one for the namespace list, and 12 per group of namespaces. The
compressed size is known only after a real run; the made-up test data needs 6 bytes per record, real
values will need more. Files are kept; OPIP reads only manifests it has not processed yet. Remove old
files only after OPIP imported them and only if they are not needed as an archive.

## Testing

Without any cluster, from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test-collector.ps1
```

Unit tests of the module (with a fake Thanos that also answers 504 to large namespace groups), then
the playbook with an inventory of the same shape against a local Prometheus that holds a small made-up
cluster in the shape of OpenShift's metrics (`tests/fixture.py`), then OPIP's importer on the result.
Every imported value must equal the value calculated by hand. `-Update` stores the result as the
sample that `scripts\test.ps1` imports.
