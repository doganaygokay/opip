# Changelog

## Unreleased

- New login page: a night-sky panel with flight routes meeting at a hub, the product and what it does,
  and the form beside it (password can be shown, the button says the directory is being asked). The
  organisation's name and logo come from the deployment (`OPIP_BRAND_NAME`, `OPIP_BRAND_LOGO_FILE`, an
  optional ConfigMap `opip-brand`), never from Git; `/api/v1/auth/state` names them and the public
  `/api/v1/auth/logo` serves the logo (PNG, SVG or WebP up to 512 KiB, SVG without scripts).
- Faster sign-in on nonprod (the user's choice): the nonprod overlay sets `OPIP_LDAP_NESTED_GROUPS`
  to false, so only direct group memberships count. The nested-group search took about 12 seconds.
- Remaining NS capacity: the explanation adds where each limiting resource stands once the new groups
  have grown to the average (current load plus their extra need, against the allocatable, in amount and
  percent). The three settings start with their defaults written in, and the hint says "Default".
- Remaining NS capacity of an active-active group (asked for by the user). Under the clusters of a group
  with more than one cluster, a "Whole group" row shows the lowest result of the chosen calculation and
  names the cluster (or clusters, on a tie) that gives it: a new application runs in every cluster of
  the group, so the cluster with the least room decides. A cluster without a number leaves the group
  without one. Frontend only.
- Remaining NS capacity: a namespace whose workloads are scaled to zero adds a measured zero to its
  group. Before, its missing usage (no pod, so nothing measured) made the group's usage unknown.
- Synthetic data has young application groups (for ADR 017). In histories of 45 days or more, a fifth
  of the groups open 3 to 25 days before the end: their namespaces are created then, have no values
  before that (as the collector drops them), and their workloads run no replicas until a first
  deployment 2 to 20 days later. The ground truth lists them as `young_groups`. Other streams of the
  generator are unchanged, so earlier seeds give the same data otherwise.
- Remaining NS capacity (ADR 017, asked for by the user; built and tested locally only). The capacity
  table on the Clusters page has a new column: how many more application groups, and about how many
  namespaces, fit per cluster, after setting aside what young groups will still need and a safety
  margin. Groups are mature from the creation date of their oldest namespace; the mature ones give the
  average profile. Request, usage and limit are calculated apart and chosen in the column; under the
  table are the three settings (group maturity, period of the average, safety margin), an explanation
  of the chosen row with its numbers, and the details side by side. New endpoint
  `GET /growth/clusters/{id}/remaining`; no migration.
- Namespace creation times from the API server (ADR 016 addendum). OpenShift's kube-state-metrics drops
  `kube_namespace_created`, so `namespace_created` stayed empty on the real clusters and empty namespaces
  were not listed. The collector now reads `metadata.creationTimestamp` with one GET per namespace and
  the token it has (`cluster-monitoring-view` allows it), keeps the answers for a day in
  `.namespaces.json` of the cluster folder, and lists namespaces from `kube_namespace_status_phase`.
  Problems with the API server leave the creation times out and never stop a run. New variable
  `opip_api_ca_file`. OPIP itself is unchanged.
- Namespace capacity (ADR 016, asked for by the user; built and tested locally only). The collector now
  collects the creation time of every namespace in scope, empty ones included, as the metric
  `namespace_created` (data contract 1.2, from `kube_namespace_created`: no new permission on the
  cluster). Each import keeps one lifecycle per namespace and creation time (table
  `namespace_lifecycles`, migration 0010); a namespace missing from a batch has been deleted. The
  Application growth page shows a new panel "Namespace capacity": new namespaces and new groups a month
  over 30, 90, 180 and 365 days, closings since collection began, how many more namespaces fit below the
  planning limit per resource of the worker nodes and which one runs out first, the day the limit is
  reached at the chosen rate, and every namespace with its creation date, age and status. Application
  groups show creation dates and include empty namespaces. Synthetic clusters get creation times too.
- Worker nodes are nodes with the worker role and no other role (ADR 014 addendum, asked for by the
  user). A worker that also carries any other role, for example storage, no longer counts in capacity
  and gets the role `other`.
- Application groups load fast on real data. On the NONPROD cluster the page gave up after 15 seconds,
  because every request read the raw workload points of the whole period. Now each import stores the
  concurrent total of every namespace per hour (table `namespace_hours`, migration 0009), and the group
  totals and their statistics are calculated in the database from that table, with the same rules and
  numbers as before (tested against the earlier calculation). After the upgrade the data worker fills the
  hours of data imported earlier, one day at a time and newest first, between its jobs; until it is done
  the page says that the period starts later.
- Application growth and EgressIP pools, slice 1 (ADR 015, asked for by the user; brought forward into
  phase 7, built and tested locally only). Capacity forecast > Application growth: application groups
  from namespace names (suffix rule, manual mappings, conflicts, system namespaces left out), what each
  group uses (concurrent totals of its environments, then mean, median, P90, P95, maximum and coverage;
  equal weight across groups), groups first seen in the metrics, applications counted once across an
  active-active pair, and a manual low, base and high growth scenario next to the measured history and
  the stored forecast: threshold dates at 70, 80, 90 and 100 %, latest request date, groups that still
  fit and the first bottleneck. Settings > EgressIP pools: pools with networks, ranges, exclusions,
  reservations and thresholds, versioned; snapshots by hand or from an in-house CSV; occupancy, flows
  and when the pool runs out, with a rate from new groups shown next to the direct rate. New permissions
  `growth.view` (may be limited to namespaces) and `network.manage`. Migration 0008 adds five tables;
  stored forecasts, recommendations and imports are unchanged. Planned: the namespace and EgressIP
  inventory (data contract 1.2) and automatic rates with backtests.
- Every node with its role (ADR 014, asked for by the user). Capacity, requests, usage and forecasts still
  count worker nodes only. Node metrics now cover control-plane, infra and other nodes too, with a label
  `node_role`; two new cluster metrics `cluster_nodes_total` and `cluster_nodes_ready` count every node.
  The cluster page shows the role of every node, both counts and a chart of all nodes, and says that
  capacity counts worker nodes only. Data contract 1.1 (`node_role` optional, absent means worker);
  collector module writes 1.1. Migration 0007 adds `node_role` to the series and marks every stored node
  series as worker. Data quality counts each cluster metric from its own first measurement.
- 0.8.0 deployed to the company NONPROD test project (2026-12-19), with login against the company
  directory; recorded in `deploy/openshift/README.md`.
- NONPROD: LDAP timeout 30 seconds (`OPIP_LDAP_TIMEOUT_SECONDS`). The nested-group search of the company
  directory takes about 12 seconds; with the default of 5 every sign-in failed.
- Data quality: cluster metrics count as expected only from their first measurement. A backfill asks for
  more history than Prometheus still keeps; those periods were counted as missing, so real clusters
  showed low coverage although no measurement was lost after collection began.

## 0.8.0 (2026-12-19)

Login and access control, ahead of phase 8 at the user's request (ADR 013). Nothing has contacted a
real directory or cluster.

- Sign-in with the company directory (LDAP or Active Directory, LDAPS or StartTLS), groups read from
  the directory including nested AD groups. No passwords are stored; sessions are kept on the server
  and end after 12 hours, or 2 hours without use. Failed sign-ins are limited per user name.
- Settings > Access control: roles built from permissions with check boxes, limited to clusters and,
  for resource optimization, to namespaces; roles given to directory groups; users with their groups
  and roles; ending a user's sessions; an audit log. Built-in role *Administrator*; administrators by
  user name from the settings, so access cannot be lost.
- Every API route requires a permission (a test checks this); cluster and namespace limits are applied
  on the server. The menu shows only the pages a user may open.
- Login is required on NONPROD and PROD; the local Docker setup runs without it as before.
- OpenShift: Secret `opip-auth` for the directory settings, optional Secret `opip-ldap-ca`, and the
  Route `opip` (edge TLS) in the NONPROD overlay, so it comes up with the deployment.
- Migration 0006 (five tables). New dependency `ldap3`.

## 0.7.x, unreleased parts

Phase 7, local part. Nothing has contacted a real cluster.

- OpenShift manifests (prepared for phase 8, at the user's request): every service in its own pod with
  one container, under the restricted SCC rules; volumes, network policies, image builds, migration
  job and a guide for deploying, upgrading and rolling back. No Route until there is a login.
  `scripts\test-openshift.ps1` tests them on a local k3s. Ready-made files for the web console
  (`deploy/openshift/console`). Base images are named with their registry. The frontend build takes an npm
  mirror (`NPM_REGISTRY`).

- AWX collection: one playbook for all clusters, a module without dependencies, PromQL for every OPIP
  metric, setup guide. Writes to `/mnt/opip/<cluster_id>/` on the bastion of each cluster.
- It uses the existing inventory (`url`, `get_cluster_resources_sa`), finds the Thanos address from the
  API address, and asks workload metrics per group of namespaces; a group that times out is split.
  Platform namespaces are left out of the workload level by default. Certificates are checked; a CA file
  per bastion can be set. The inventory needs no change: all OPIP settings are extra variables of the
  job template.
- `scripts\test-collector.ps1` runs the playbook against a local Prometheus with a made-up cluster and
  checks what OPIP imports against values calculated by hand.
- Collector: a pod of a DeploymentConfig is reported by OpenShift with two owners (the DeploymentConfig
  and its ReplicationController), which made every workload query fail with HTTP 422 on the first real
  cluster. The DeploymentConfig is now kept, and no pod can have two owners.
- OpenShift: the frontend can be built outside the cluster and packaged there
  (`scripts/build-frontend-openshift.ps1`, BuildConfig `opip-frontend-prebuilt`), for clusters whose
  builds cannot reach npm. The first deployment is recorded in `deploy/openshift/README.md`.
- Collector: a pod that moved to another node (for a while reported on both) no longer fails the pod
  count queries with HTTP 422; each pod counts on one worker node.
- Collector tests: one job for two clusters (`opip_clusters: a,b`) is tested; each cluster keeps its own
  host variables, folder and lock.
- Collector: folders are created readable by everyone (755, files 644). With become they were readable
  by root only, so the files could not be copied to OPIP.
- Importing a folder with thousands of processed batches takes 0.5 instead of 19 seconds.
- Real data with hourly batches no longer shows as out of date after half an hour.
- The source check reads the newest batches when a folder has more than 20,000.

## 0.7.0 (2026-12-18)

Phase 6: local maturation. Measurements are in `docs/load-test.md`.

- A second worker for forecasts, model tests and recommendations. They no longer wait for imports or generated data.
- Imports are about twice as fast.
- Prediction intervals are widened by what tests on past data show. The forecast says by how much.
- Suggestions for unusual days and model tests are faster.
- A job continues after a lost database connection. Data deleted during an analysis is explained.
- Scripts for backup, restore and load tests.
- Clusters without data can be deleted.
- Slow requests and slow database statements are logged.
- Fixed: the cluster table was too wide, the SYNTHETIC badge could break in two, a threshold that was already reached showed
  "No date" for the interval, and a decimal point in Turkish messages.
- No migration. Existing data is kept; stored forecasts keep their old intervals.

## 0.6.0 (2026-12-17)

Phase 5: resource optimization, and a second language.

- Recommended CPU and memory requests for every container, with reason, risk, warnings and the usage
  they are based on. "No recommendation" when the data does not support one.
- Totals of requests that could be freed or are missing, per resource and by risk.
- Filters, details with a usage chart, CSV export, and YAML patches to review. Nothing is applied.
- The history of a single container is now visible.
- The whole interface in English and Turkish, chosen in the top bar. Numbers and dates follow the language.
- Migration `0005`. Existing data is kept.

## 0.5.0 (2026-12-17)

Phase 4: validation and business events.

- Model performance page: every model is tested on past data it had not seen, for six horizons. Errors,
  bias, interval coverage, training windows, and the chosen model with its reason.
- Automatic model choice for each metric, now the default. Exponential smoothing added.
- Business events: temporary, permanent, recurring, changed growth, and added or removed nodes. The
  effect of past events is estimated, so a migration no longer counts as growth.
- What-if events, and the forecast with and without events in one chart.
- Suggestions for unusual days that belong to no event.
- Forecasts can start earlier and are compared with what was measured afterwards.
- Forecasts warn when their prediction interval was too narrow on past data.
- Migration `0004`. Existing data and forecasts are kept.

## 0.4.0 (2026-12-17)

Phase 3: capacity forecasting.

- Five models: naive, seasonal naive, linear, Huber and Theil-Sen regression.
- A forecast covers CPU, memory and pods of a cluster together, 1 to 180 days ahead. The worker
  calculates it and it stays stored until it is deleted.
- Dates at which 70, 80, 90 and 100% of capacity and the warning threshold of the cluster are reached,
  at peak hours and on average. No date without growth.
- Worker nodes needed, from CPU, memory and pods together, with a headroom.
- Prediction intervals at 80% and 95% where the history supports them, and warnings where it does not.
- Migration `0003`. Existing data is kept.

## 0.3.0 (2026-12-17)

Phase 2: capacity dashboard.

- API for metric history with averages, lowest and highest values per time bucket, ratios of two
  metrics, node state, and CSV export of the stored measurements.
- History charts of CPU, memory, pods and worker nodes, for a cluster and for each of its nodes.
- Period, statistic and node filters, kept in the page address.
- Comparison of up to six clusters, including how an active-active group shares its load.
- Overview charts of used capacity, separately for real and synthetic clusters.
- Clusters whose real data is out of date are marked as stale.
- New dependency: ECharts, loaded only when a chart is shown.

## 0.2.0 (2026-12-17)

Phase 1: synthetic data and data foundation.

- Data contract 1.0 with per-replica container metrics.
- Cluster management: add, edit, disable, thresholds, data folder with browser and source test.
- Synthetic data generator with ten scenarios, 14 to 365 days and a repeatable seed, in the UI and on
  the command line. Ground truth is stored separately.
- Importer with checksums, validation, duplicate detection and one transaction per batch.
- Worker container with job progress, cancellation, restart and automatic imports.
- Import history, data quality, cluster list and cluster details with the latest measured values.
- Overview shows totals of measured values, separately for real and synthetic clusters.
- Migration `0002`. Existing clusters are kept.
- The API refuses unknown host names and changes requested by other websites.

## 0.1.0 (2026-12-17)

Phase 0: repository and local infrastructure.

- Docker Compose stack with frontend, backend, one-shot migration and PostgreSQL.
- Development override with live reload, and an isolated test stack.
- FastAPI backend with liveness, readiness and a read-only cluster list.
- First migration: `cluster_groups` and `clusters`.
- React interface with navigation, light and dark themes, system status and labeled planned pages.
- Scripts to create `.env`, run all tests and check the running stack.
- Project documentation and the first four architecture decision records.
