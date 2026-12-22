# Roadmap

Thirteen phases, each ending with a working and tested product. A phase starts only after the previous
one is accepted. `PROJECT_CONTEXT.md` section 21 holds the original task lists.

| Phase | Name | Depends on | State |
|---|---|---|---|
| 0 | Repository and local infrastructure | | Accepted |
| 1 | Synthetic data and data foundation | 0 | Accepted |
| 2 | Capacity dashboard | 1 | Accepted |
| 3 | Capacity forecasting | 2 | Accepted |
| 4 | Validation and business events | 3 | Accepted |
| 5 | Resource optimization | 1, 2 | Accepted |
| 6 | Local maturation | 1 to 5 | Accepted |
| 7 | AWX and real data | 6, **user approval** | In progress: local part done, needs the user |
| 8 | First NONPROD deployment | 7, **user approval** | Manifests prepared and tested locally; not deployed |
| 9 | Long-term pilot | 8 | Planned |
| 10 | Active-active OPIP | 9, **architecture approval** | Planned |
| 11 | Multi-cluster expansion | 9, company approval | Planned |
| 12 | Advanced features | Chosen individually | Planned |

## Phase 0: Repository and local infrastructure

**Objective:** a local foundation that starts with one command.
**Deliverables:** Compose stack, backend, frontend, first migration, scripts, documentation.
**Tasks:** documentation, repository structure, containers, migrations, health endpoints, layout and navigation.
**Acceptance:**

- [x] Docker Compose starts
- [x] Frontend opens in a browser
- [x] Backend health endpoint responds
- [x] PostgreSQL connection works
- [x] Migrations run
- [x] Data persists across restarts
- [x] Navigation works

**Tests:** unit, integration, frontend and smoke tests; see `TEST_PLAN.md`.
**Limitations:** no metrics, no cluster editing, no authentication.

## Phase 1: Synthetic data and data foundation

**Objective:** realistic, reproducible data reaches the database through the final import path.
**Deliverables:** final data contract, cluster management, generator (UI and CLI), importer, worker, data quality page.
**Tasks, in order:**

1. Finalize the contract; add tables for metrics, data sources, datasets, jobs and imports.
2. Cluster create, edit and disable in API and UI.
3. Job table and `opip-worker` with progress, cancellation and safe restart.
4. Importer with validation, duplicate detection and path protection.
5. Generator with seed, profiles and separately stored ground truth.
6. Import history and data quality pages.

**Acceptance:**

- [x] A synthetic cluster can be created in the UI
- [x] 14 to 365 days can be selected
- [x] A dataset is generated without blocking the UI
- [x] Generated files are imported into PostgreSQL
- [x] The same dataset is not imported twice
- [x] Invalid files are reported
- [x] Data survives a restart
- [x] The cluster page shows the generated values

**Tests:** idempotency, seed reproducibility, path traversal, invalid files, job restart.
**Limitations:** synthetic data only; its realism is an assumption until phase 7.

## Phase 2: Capacity dashboard

**Objective:** explore history correctly and quickly.
**Deliverables:** overview figures, cluster details, comparison, active-active groups, CSV export.
**Tasks:** metric query API with downsampling, charts (ECharts), filters, freshness indicators, node details.
**Acceptance:**

- [x] Both synthetic clusters are visible and can be switched
- [x] Aggregations are correct and charts match the database
- [x] All filters work
- [x] Synthetic and real sources are distinguished

**Tests:** API results compared with direct SQL; chart mapping; filters.
**Limitations:** history only.

## Phase 3: Capacity forecasting

**Objective:** forecast CPU, memory and pods with honest uncertainty.
**Deliverables:** naive, seasonal naive, linear, Huber and Theil-Sen models; forecast page; stored forecasts.
**Tasks:** forecast jobs, horizons, threshold crossing, node calculation, prediction intervals where valid.
**Acceptance:**

- [x] Forecasts are started from the UI, use stored data and are saved
- [x] Crossing dates are correct
- [x] Known trends are recovered within the documented tolerances
- [x] Zero or negative growth gives no misleading date
- [x] Insufficient data produces a warning

**Tests:** deterministic trends, constant and falling series, gaps, crossings.
**Limitations:** not yet backtested; node count is theoretical.

## Phase 4: Validation and business events

**Objective:** measure whether forecasts can be trusted.
**Deliverables:** backtesting, model performance page, event registration, basic what-if simulation.
**Tasks:** rolling-origin evaluation, error metrics, model selection, interval coverage, training window comparison, ground truth validation.
**Acceptance:**

- [x] Models are evaluated on unseen data and leakage tests pass
- [x] Peaks and permanent changes are distinguished
- [x] Performance is visible in the UI and forecasts can be compared with actuals
- [x] No unsupported confidence claims

**Tests:** leakage, coverage, peak robustness, no double counting of past events.
**Limitations:** long horizons need long history. Intervals are too narrow after changes that nobody
registered; the forecast says so.

## Phase 5: Resource optimization

**Objective:** find requests that do not fit observed usage.
**Deliverables:** recommendations per container, risk indicators, dashboard of freed requests, YAML and CSV export.
**Tasks:** percentiles, throttling and OOM analysis, HPA awareness, filters.
**Acceptance:**

- [x] Recommendations use history and treat CPU and memory separately
- [x] Over- and under-provisioned synthetic workloads are identified
- [x] Unsafe recommendations are excluded or flagged
- [x] Totals equal the sum of workloads
- [x] No code path can change a cluster

**Tests:** percentiles, totals, insufficient data, risk cases.
**Limitations:** gains are request capacity, not money. Autoscaler and JVM settings are not visible to OPIP.

## Phase 6: Local maturation

**Objective:** stable under realistic volume.
**Deliverables:** load test report, database measurements, tested backup and restore, fixes.
**Tasks:** 14 to 365 day datasets, many clusters, missing and duplicate data, concurrent use, partitioning decision.
**Acceptance:**

- [x] Stable under a documented load, with large datasets not blocking the UI
- [x] Forecast and rightsizing calculations validated
- [x] Imports are idempotent and errors stay isolated
- [x] Critical tests pass and limitations are documented

**Tests:** performance, restart during jobs, restore.
**Limitations:** results apply to this computer (`docs/load-test.md`).

## Phase 7: AWX and real data

**Objective:** import real data without changing importer or analytics.
**Deliverables:** shared collection playbook, job template parameters, backfill, metric validation report.
**Tasks:** verify metric queries, collect the available history, configure approved folder access, compare with the OpenShift Console.
**Acceptance:**

- [ ] Independent AWX job per cluster
- [ ] Files are persistent and follow the contract
- [ ] Folders are configurable in the UI and new files import incrementally
- [ ] Values match the monitoring source within a documented tolerance
- [ ] Real and synthetic data stay separate

**Tests:** sample AWX output through the importer before any real connection (`scripts\test-collector.ps1`).
**Brought forward (2026-12-22, user request, ADR 015):** application groups, a manual growth scenario and
EgressIP pools, built locally on synthetic and stored data. Slice 1 done; slice 2 (namespace and EgressIP
inventory, data contract 1.2) and slice 3 (automatic rates, age profiles, backtests of the scenario) are
planned. They do not change the acceptance criteria above.
**Limitations:** AWX writes to `/mnt/opip/<cluster_id>/` (decided by the user). How the files reach the
local OPIP in this phase is still open. Real history is kept for about two weeks.

## Phase 8: First NONPROD deployment

**Objective:** run on one NONPROD cluster and analyze two.
**Deliverables:** manifests, image publishing, probes, NetworkPolicy, access control, rollback guide.
**Tasks:** restricted SCC, HTTPS Route, secrets, persistence, migration job, backup.
**Acceptance:**

- [ ] Authorized users reach the application over HTTPS
- [ ] PostgreSQL data persists and both datasets are visible
- [ ] No cluster-admin and no PROD access
- [ ] Restarts lose no data and jobs continue

**Tests:** deployment, restart, restore, unauthorized access.
**Limitations:** one instance. Authentication must exist before this phase ends.

**Done ahead of the phase (2026-12-18, at the user's request):** manifests with one container per pod,
restricted-SCC security settings, probes, resources, volumes, migration job, network policies, image
builds, a disabled Route, and the rollout, upgrade, backup and rollback guide (`deploy/openshift/README.md`,
ADR 012). Tested on a local k3s with the restricted profile (`scripts\test-openshift.ps1`). Open:
deployment, login, Route, shared-folder volume, restore test in OpenShift.

**Also done ahead (2026-12-19, at the user's request):** login with the company directory, roles from
permissions given to directory groups, cluster and namespace limits, audit log, Route in the NONPROD
overlay (ADR 013). Open: first sign-in against the real directory, the "unauthorized access" test there.

## Phase 9: Long-term pilot

**Objective:** prove usefulness on real data, without a fixed end date.
**Deliverables:** weekly performance reports, reliability and overhead measurements, defect list.
**Tasks:** continuous collection and evaluation, retention, user feedback.
**Acceptance:**

- [ ] Collection and imports are reliable
- [ ] Forecasts beat the baselines and intervals are justified
- [ ] Recommendations are validated by their owners
- [ ] No security violation or uncontrolled change; restore is documented

**Tests:** targets in `PROJECT_CONTEXT.md` section 25.
**Limitations:** two clusters.

## Phase 10: Active-active OPIP

**Objective:** OPIP survives the loss of one cluster.
**Deliverables:** approved ADR for database and jobs, failover procedure.
**Tasks:** single-writer database topology, replication, job locking, RPO and RTO.
**Acceptance:**

- [ ] Database and job architecture approved beforehand
- [ ] No duplicate import when two instances see the same file
- [ ] Failover meets the agreed RPO and RTO without split-brain

**Tests:** failover, network partition, concurrent jobs.
**Limitations:** depends on company network and storage.

## Phase 11: Multi-cluster expansion

**Objective:** add clusters through configuration only.
**Deliverables:** onboarding guide; additional NONPROD, DMZ and PROD clusters as approved.
**Tasks:** for each cluster: AWX template, folder, access, UI entry, quality check.
**Acceptance:**

- [ ] A cluster is added without a code change or image build
- [ ] Its data passes the quality check

**Tests:** onboarding rehearsal, scale test.
**Limitations:** PROD and DMZ need separate approval.

## Phase 12: Advanced features

**Objective:** extend OPIP according to pilot results.
**Deliverables:** chosen from N+1/N+2 and failover simulation, scheduling simulation, Monte Carlo risk,
PVC and EgressIP forecasting, anomaly and change point detection, Kalman filter, SARIMAX, SLO
analytics, upgrade risk, Keycloak SSO, RBAC, audit log, reports, GitOps and CI/CD.
**Tasks, acceptance and tests:** defined for each feature before work starts.
**Limitations:** not designed yet.
