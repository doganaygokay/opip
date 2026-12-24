# Metric validation report

Phase 7. Fill in one table per cluster after `opip_mode: check` (ansible/README.md, Verifying).

**Status: not done yet.** The queries were tested only against a local Prometheus with made-up data
(`scripts\test-collector.ps1`). No real cluster has been checked.

## Cluster: <cluster_id>

Time of the check (UTC): <YYYY-MM-DDTHH:00:00Z>. OpenShift version: <4.18 or 4.20>. Checked by: <name>.

| OPIP metric | OPIP value | Reference value | Where the reference comes from | Difference | Within tolerance |
|---|---|---|---|---|---|
| cluster_cpu_allocatable | | | | | |
| cluster_memory_allocatable | | | | | |
| cluster_pods_max | | | | | |
| cluster_cpu_request | | | | | |
| cluster_memory_request | | | | | |
| cluster_workers_total | | | | | |
| cluster_workers_ready | | | | | |
| cluster_nodes_total | | | | | |
| cluster_nodes_ready | | | | | |
| cluster_pods_running | | | | | |
| cluster_pods_pending | | | | | |
| cluster_cpu_usage | | | | | |
| cluster_memory_working_set | | | | | |
| node_cpu_request of one worker | | | | | |
| container_cpu_request of one container | | | | | |
| container_memory_working_set of one container | | | | | |
| namespace_created of one namespace | | | | | |

Metrics without data (`without_data`): <none or list>.

Changes to `queries/openshift-4.yml` because of this check: <none or list with reason>.
