# ADR 011: Metric collection with AWX

Status: accepted, 2026-12-18. The shared folder was named by the user.

## Context

The specification asks for one AWX playbook, one job template per cluster, a backfill of the history
that Prometheus still holds (about two weeks), and files on a persistent shared folder. The user stated
that every cluster has a shared folder mounted at `/mnt/opip/`, where Ansible writes. No real cluster
may be contacted before the user approves it, so everything had to be testable locally.

## Decision

- **A module in Python without dependencies** (`ansible/roles/opip_collect/library/opip_collect.py`) queries Thanos,
  converts the series and publishes batches. Plain Ansible tasks (`uri`, templates) would need hundreds
  of lines of Jinja for the conversion, and extra Python packages would need a custom execution environment.
- **PromQL lives in a data file** (`queries/openshift-4.yml`), with placeholders for the worker selection
  and the workload owner, so a query can be corrected without changing code.
- **Periods of one hour, gaps found from the manifests.** Each run collects whatever is missing in the last
  14 days, newest first and then oldest first. Backfill, regular collection and repair of an outage are the
  same job. There is no state file that could get lost or disagree with the folder.
- **Atomic publishing**: everything is queried first, then files are written under temporary names, renamed,
  and the manifest is written last. A lock file keeps two runs of one cluster apart.
- **The structure of the team's existing Thanos tasks** (`örnekansible.txt`, not in the repository):
  one inventory host per cluster with `url` and the token `get_cluster_resources_sa`, the module run on
  the bastion with `delegate_to`, the Thanos address derived from the API address, and workload queries
  per group of namespaces, because a query over all namespaces timed out (504) there. A group that times
  out is halved. Unlike the existing tasks, certificates are checked (a CA file per bastion) and no
  `oc login` is needed.
- **The output folder must be a mount point** unless configured otherwise, so a missing mount does not fill
  a temporary container.
- **Missing stays missing**: no `or vector(0)`, no zero for a failed query. Throttling of containers without a
  CPU limit is missing, not zero.
- **Tested against real Prometheus**: `scripts\test-collector.ps1` loads raw metrics in the shape of
  kube-state-metrics, cAdvisor and the scheduler into Prometheus, runs the playbook and compares what OPIP
  imports with values calculated by hand. The result is kept as a sample that the normal tests import.

## Alternatives

- **Prometheus remote write or federation into OPIP:** needs network access from the clusters to OPIP and
  changes on the monitoring stack; the specification chose files.
- **A batch per run instead of per period:** backfill and gaps would need separate logic and state.
- **Larger periods (a day):** fewer files, but the newest data would be up to a day old.

## Consequences

- About 8,760 manifests per cluster and year. The importer skips manifests it has processed without
  reading them again (0.5 seconds for 8,760), and staleness allows for two periods.
- The queries are assumptions about OpenShift's metrics until they are checked on a real cluster.
- The module runs where `/mnt/opip` is mounted: on the bastion of each cluster in this environment
  (`opip_output_host`), or in the execution environment when it has the folder.
- Platform namespaces (`openshift-*`, `kube-*`, `default`) are left out of the workload level by default;
  cluster and node values still include their pods.
