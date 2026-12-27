# Project status

Last updated: 2026-12-27

| | |
|---|---|
| Current version | 0.8.0 |
| Current phase | 7, local part done; the rest needs the user |
| Database schema version | `0010` (NONPROD shows the application growth page since 2026-12-23, so it runs at least `0008`) |
| Deployment status | Local Docker Desktop, and 0.8.0 with login on a company NONPROD test cluster (2026-12-19; deploy/openshift/README.md) |

## Completed tasks

- 2026-12-27: remaining NS capacity per cluster (ADR 017), a column of the capacity table on the
  Clusters page with its settings, explanation and details. Tested locally.

Phases 0 to 6 (phase 6 accepted 2026-12-18).

Phase 7, without contact to any real system:

- AWX playbook, module and queries for all OPIP metrics (`ansible/`), with setup guide and job template
  example. Built on the team's existing Thanos tasks: same inventory (`url`, `get_cluster_resources_sa`),
  module on the bastion, workload queries per group of namespaces with splitting on timeouts.
- Backfill, regular collection and repair of gaps in one job; atomic publishing; lock per cluster.
- Tested against a local Prometheus with a made-up cluster; OPIP imports the result exactly as calculated.
- Importer skips processed manifests; staleness allows for hourly batches; the source check reads the newest manifests.

Prepared for phase 8 at the user's request (2026-12-18): OpenShift manifests in `deploy/openshift`, one
container per pod (ADR 012), tested on a local k3s with the restricted Pod Security profile.

Done ahead of phase 8 at the user's request (2026-12-19): login with the company directory (LDAP/AD),
roles built from permissions and given to directory groups, cluster and namespace limits, audit log,
Settings > Access control (ADR 013). The NONPROD overlay has a Route again. Deployed on 2026-12-19:
the user signed in with the company directory over the Route; roles and limits are not yet tested there.

Asked for by the user (2026-12-20, ADR 014): node metrics for every node with its role, and two cluster
counts of all nodes, for the health of the cluster; capacity still counts worker nodes only. Done and
tested locally; not yet deployed, and the collector files must be copied again after the deployment.

Asked for by the user (2026-12-22, ADR 015, `docs/application-growth.md`), brought forward into phase 7
and built locally only: **application growth and EgressIP pools, slice 1.** Application groups from
namespace names with manual mappings, their concurrent consumption, groups first seen in the metrics,
applications counted once across an active-active pair, a manual low/base/high growth scenario with
threshold dates, latest request date, groups that fit and the first bottleneck, next to the measured
history and the stored forecast; EgressIP pools with versions, snapshots by hand or CSV, and when they
run out. Not deployed. Slices 2 (namespace and EgressIP inventory, data contract 1.2, new read access on
the clusters) and 3 (automatic rates, age profiles, backtests of the scenario) are planned.

Asked for by the user (2026-12-24, ADR 016): **namespace capacity.** Creation times of every
namespace from kube-state-metrics (`namespace_created`, data contract 1.2), namespace lifecycles,
opening and closing rates, how many more namespaces fit and when the planning limit is reached; worker
nodes are those with the worker role alone (ADR 014 addendum). Built and tested locally; not deployed,
and the collector files must be copied again after the deployment.

## In progress

Phase 7. Both NONPROD clusters (an active-active pair) are collected every 15 minutes and imported into
OPIP on OpenShift, in one active-active group (2026-12-20, reported by the user). Files are still copied
to OPIP by hand. Next: validate the models on the real history; compare the totals with the Console.

## Next tasks

In order, with the open questions: `HANDOFF.md`, "Next steps".

## Current architecture

Frontend (nginx), backend (FastAPI), two workers (data, analyses), PostgreSQL and a one-shot migration container.
Details: `ARCHITECTURE.md`.

## Working features

- Cluster management: add, edit, disable, thresholds, data folder with browser and source test, deletion while it has no data.
- Synthetic data: ten scenarios, 14 to 365 days, repeatable seed, progress, cancellation, deletion;
  also on the command line. From 45 days, a fifth of the application groups are young (opened in the
  last weeks, deploying later), so the remaining NS capacity has both mature and young groups.
- File import on request or on a schedule, import history with reasons, data quality.
- Overview, cluster list and cluster details with the latest measured values and history charts.
- Node details, comparison of up to six clusters, distribution within active-active groups.
- Capacity forecasts with six models and an automatic choice: threshold dates, growth, worker nodes, prediction intervals.
- Model performance: models tested on past data, with errors, interval coverage and training windows.
- Business events, what-if events and suggestions for unusual days; forecasts with and without events.
- Forecasts compared with later measurements.
- Recommended CPU and memory requests per container, with reason, risk, usage chart, totals, filters, CSV
  and YAML export. Nothing is applied to a cluster.
- English and Turkish interface, chosen in the top bar.
- Filters for period, statistic and node; CSV export of stored measurements.
- Backup, restore and load test as scripts.
- Application growth (Capacity forecast > Application growth) and EgressIP pools (Settings), slice 1 of ADR 015.
- Swagger at `/docs`.

## Known issues

- Prediction intervals are widened from tests on past data and contain 80% of later measurements on average, but only
  72% at 30 days ahead with 90 days of history. With less than three past tests they are not widened.
- CPU usage misses its accuracy target at 7 days: WAPE 5.5% (target 5%).
- Suggestions for unusual days take up to 5 seconds when 10 users ask for a cluster with 100 nodes and a year of history.
- A change of growth has to be noticed and registered by the user. Small steps (below 3%) are not suggested, and
  ordinary days sometimes are.
- With 90 days of history only horizons up to 14 days have enough tests. Two weeks of real data cannot be tested.
- All validation results are from synthetic data.
- Each worker runs one job at a time: two analyses wait for each other, and so do a generation and an import. A
  model test takes under a minute to 1.5 minutes per cluster.
- Sign-in on the company directory takes over 10 seconds: its nested-group search takes about 12
  seconds (timeout raised to 30 on NONPROD). `OPIP_LDAP_GROUP_BASE_DN` may shorten it; not tried.
- Roles given to directory groups and the cluster and namespace limits are tested against an in-memory
  directory only, not yet on the real one.
- Locally there is no login (`OPIP_AUTH_MODE=none`); acceptable because all ports are bound to localhost.
- Some forms (forecast, model test, recommendations, events) are still shown to users who may only view;
  the server refuses them with "You do not have permission for this".
- Users limited to namespaces see only resource optimization and application groups (their namespaces,
  marked partial); forecasts, scenarios, pools and capacity are cluster wide.
- Application groups (ADR 015, slice 1): the first running pod in the metrics is an observation, not a
  creation date; closings, lifecycles, namespaces outside the suffix rule and EgressIP data need the
  inventory of slice 2 (planned). Request totals of a group use `max` per container × replicas, approximate
  when replicas differ. Group totals come from hourly namespace totals stored at import (migration 0009),
  never from the raw points; after the upgrade the data worker fills the earlier hours day by day, and the
  page says so until it is done. Measured locally: the synthetic cluster (30 namespaces) took 0.8 s for
  30 days and 2 s for 90 days (before: 6.6 s and 11.3 s); 500 namespaces of hourly totals took about 2 s
  for 7 days and 5 s for 30 days in the test database, so 90 days of such a cluster may take about 15 s.
  The time grows with namespaces x hours, not with workloads, containers or moments. The interface waits
  30 s for this request (the limit of the route and of database statements). If real clusters need more,
  the next step is to calculate the groups as a job and keep the result. The scenario is not validated by backtests yet, so it gives no confidence.
- A cluster with real data can be disabled but not deleted. There is no retention period yet (phase 9).
- Node usage counts containers only, like the cluster. The node list of the OpenShift Console shows the
  whole machine (system services, kernel) and is clearly higher (checked by the user on one worker,
  2026-12-20). Total node usage is not collected.
- Synthetic clusters have worker nodes only.
- Thresholds of the recommendations are initial values, tested on synthetic data only. Autoscaler settings,
  JVM heap sizes and month-end loads outside the period are not visible to OPIP.
- Each cluster keeps only its newest recommendations.
- CSV headers, YAML comments, API messages and logs are in English. Data names are not translated.
- In a number field, a point is always a decimal separator: "1.500" means 1.5 in Turkish as well.
- Charts and the interface use the time zone of the browser; CSV files use UTC.
- Synthetic growth is linear and nobody adds nodes to keep up with it. Long histories can end far
  above 100% of capacity; the form shows the expected end value before generating.
- The realism of synthetic data is an assumption until phase 7.
- A node or workload that is silent for more than a day while others report counts as removed, not as
  missing data.
- Swagger UI loads its scripts from a public CDN, so `/docs` needs internet access. The application does not.
- The application connects as the PostgreSQL superuser created by the image. Use a restricted role before phase 8.
- Backups are made by hand. They are not encrypted. The restore has no automated test.
- Load results apply to this computer and to synthetic data.
- The PromQL queries run on two real clusters, but their values are not yet compared with the Console. OOM kills are approximated from the last
  termination reason. Capacity assumes that applications run on nodes with only the worker role.
- Namespace creation times come from the API server (`kube_namespace_created` does not exist on
  OpenShift, checked on NONPROD 2026-12-25). That the collector's token may get namespaces and that AWX
  reaches the API address is not yet checked on a real cluster. The opening rate describes the namespaces that exist: namespaces deleted before
  collection began are unknown, and closings count as zero until collection covers the chosen window.
- Namespace capacity assumes that a new namespace uses what an existing one uses on average; there is no
  profile by age yet.

## Test results

2026-12-27, Windows 10, Docker Desktop (remaining NS capacity, ADR 017): `scripts\test.ps1` passed
(backend lint, formatting, mypy strict, 545 tests, among them the acceptance example: 12 groups, about
42 namespaces, limited by CPU, and 22 groups (77) with 0 %; the integration test imports two clusters
and checks request and usage against hand calculations; collector 27; frontend lint, types, 136 tests,
137 after the last change, which ran on its own). The endpoint answered in about 3 s per synthetic
cluster on the local stack (no creation times there, so insufficient data, as expected).

2026-12-25, Windows 10, Docker Desktop (creation times from the API server, ADR 016 addendum): collector
unit tests 27 passed (a fake API server: values from the moment of creation, one GET for three batches,
asked again after a day, a deleted namespace, refusal, no answer and no api_url leave the times out and
collection goes on). `scripts\test-collector.ps1` passed: Prometheus without `kube_namespace_created`, as
on OpenShift, a fake API server for the creation times, OPIP importing every value as calculated.

2026-12-24, Windows 10, Docker Desktop (namespace capacity, ADR 016, migration 0010): `scripts\test.ps1`
parts all passed (backend lint, formatting, mypy strict, 523 tests, among them rates, room and dates
against hand calculations: 60 namespaces fit, limit on day 1800, memory 22 on day 675; lifecycles over
two batches, repeated in any order; collector 20; frontend lint, types, 129 tests).
`scripts\test-collector.ps1 -Update` passed: the playbook against local Prometheus with an empty
namespace and a worker that also has a storage role (role `other`), every metric with data, OPIP
importing every value as calculated. Migration 0010 ran on the local database with data; the endpoint
answered in 1.2 s on a synthetic cluster imported before creation times existed (no inventory, as
expected). `scripts\smoke.ps1`: 16 of 16 passed on the new images.

2026-12-23, Windows 10, Docker Desktop (hourly namespace totals, migration 0009): `scripts\test.ps1`
passed (backend lint, formatting, mypy strict, 506 tests, among them the group statistics of the
database against the reference calculation of `consumption.py` for buckets of 1, 2 and 6 hours, an hour
split over two batches, and the filling of earlier hours giving what the import wrote; collector 20;
frontend lint, types, 126 tests). Migration 0009 ran on the local database with data; the worker filled
about 1.9 million hourly totals of 100 days of two synthetic clusters in about 70 seconds.
`scripts\smoke.ps1`: 16 of 16 passed.

2026-12-22, Windows 10, Docker Desktop (application growth and EgressIP pools, ADR 015):
`scripts\test.ps1` passed (backend lint, formatting, mypy strict, 496 tests, among them the acceptance
cases of the request: 2 x 0.4 + 3 x 0.2 = 1.4 cores, 40/90/25 days, 100/90 addresses with 0.4 a day and
5/28/50 days; collector 20; frontend lint, types, 126 tests). Migration 0008 ran on the local database with
data. `scripts\smoke.ps1`: 16 of 16 passed. The new endpoints answered on the local synthetic clusters.

2026-12-20, Windows 10, Docker Desktop (node roles, ADR 014): `scripts\test.ps1` passed (backend lint,
formatting, mypy strict, 446 tests; collector 20; frontend lint, types, 116 tests).
`scripts\test-collector.ps1 -Update` passed: the playbook against local Prometheus with control-plane,
infra, worker and a node without a role, every imported value equal to the hand calculation.
Migration 0007 ran on the local database with data (360 node series marked worker). `scripts\smoke.ps1`: 16 of 16 passed.

2026-12-19, Windows 10, Docker Desktop (with login and access control, 0.8.0):

| Check | Result |
|---|---|
| Backend lint, formatting, mypy strict | Passed |
| Backend tests | 438 passed, including the import of the AWX sample, login against an in-memory directory, and cluster and namespace limits |
| Collector unit tests (`ansible/tests`) | 27 passed on Python 3.13 (2026-12-25); 19 passed once by hand on Python 3.9 before the folder-permission test was added |
| `scripts\test-collector.ps1`: playbook against local Prometheus, imported by OPIP | Passed 2026-12-18: 2,832 values equal the hand calculation (now with a DeploymentConfig pod that has two owners, as on the real cluster), second run adds nothing, every query returns data; one job for two clusters at once gives each its own folder, address and records; a pod reported on two nodes (moved) counts once (2026-12-19) |
| Frontend lint, type check | Passed |
| Frontend tests | 116 passed |
| `scripts\smoke.ps1` | 16 of 16 passed (2026-12-19, without login as locally configured) |
| `scripts\test-openshift.ps1`: manifests on k3s, restricted profile, arbitrary UID | 2026-12-19 with 0.8.0: 9 of 9 passed on the second run; the first run failed the UID check once (not reproduced). Highest memory 123 MiB (PostgreSQL), about 100 MiB for the backend. The local overlay runs without login |
| Importer with 8,760 processed manifests | 0.5 s instead of 18.7 s |

Phase 6 measurements: `docs/load-test.md`. The queries run on two real clusters since 2026-12-18. The browser and manual
checks are not automated.

## Decisions by the user

- 2026-12-17: no Git repository for now. 2026-12-18: the project goes to Git so it can continue in the
  company environment; next steps are in `HANDOFF.md`.
- 2026-12-17: no early export of real history is planned. Real history is kept for about two weeks, so
  OPIP starts phase 7 with at most that much.

- 2026-12-18: AWX writes the files to `/mnt/opip/<cluster_id>/`. The folder is mounted on the bastion
  of every cluster, so the collection runs there.
- 2026-12-18: during phase 7 the user copies the files to `data\incoming\<cluster_id>\` on this computer.
- 2026-12-18: applications run only on worker nodes.
- 2026-12-18: on OpenShift every service runs in its own pod with one container. The user deploys.
- 2026-12-18: workloads are collected for namespaces matching `-(dev|test|uat|preprod)$`
  (`opip_namespace_include`).
- 2026-12-18: the AWX inventory stays as it is (clusters, `url`, token). Every OPIP setting is an
  extra variable of the job template of each cluster (`ansible/examples/job-template-nonprod-01.yml`).
- 2026-12-19: login directly against the company directory, with roles built from permissions and
  given to directory groups, including roles limited to namespaces (application owners) and view-only
  roles (infrastructure). Secrets in OpenShift Secrets; the Route comes with the deployment. The user's
  own administrator account is set only in the Secret.
- 2026-12-18: approved that the user's team creates the AWX job templates for nonprod-01 and nonprod-02,
  runs `opip_mode: check` and then the first collection. Claude does not contact any of these systems.

## Pending decisions

- Whether the existing token `get_cluster_resources_sa` may be used, or a separate account limited to
  `cluster-monitoring-view` (`ansible/awx/service-account.yml`).
