# Handoff: continuing OPIP in the company environment

Written 2026-12-18, when the project moved from the user's own computer to Git and the company
environment. Read this first, then `CLAUDE.md` and `PROJECT_STATUS.md`. Keep this file current: when a
step below is done, mark it and add what came out of it.

## Where the project stands

As of 2026-12-20, version 0.8.0 plus one unreleased fix. Phases 0 to 6 are accepted; phase 7 (AWX and
real data) is in progress; login and OpenShift manifests from phase 8 were done ahead at the user's request.

- **Collection runs.** One AWX job template collects both NONPROD clusters (an active-active pair) every
  15 minutes into `/mnt/opip/<cluster_id>/` on the bastion. The inventory is unchanged; all settings are
  extra variables of the template. Namespaces: `-(dev|test|uat|preprod)$`. Token: the existing inventory
  variable `get_cluster_resources_sa`.
- **OPIP 0.8.0 runs on OpenShift** in the user's development project on a company test cluster, with
  sign-in against the company directory and a Route (`deploy/openshift/README.md`, ADR 012 and 013).
  The user signed in. Roles given to groups and the namespace limits are not yet tested there.
- **Both clusters are imported** and in one active-active group. Files go from the bastion to OPIP by
  hand (`oc rsync` through the `opip-upload` pod, then Import now), so OPIP shows "Stale" in between.
- **Not deployed yet:** the data quality fix (commit `a7ce433`). It needs a new backend image and
  the user's approval; the coverage is recalculated at the next import.
- The queries run on both real clusters and return data, but their values are not yet compared with the
  OpenShift Console (`docs/metric-validation.md` is empty; filled in, it stays inside the company).
- Claude on the user's own computer never connects to the clusters. Every `oc` command that changes a
  cluster needs the user's approval; check `oc whoami --show-server` and `oc project` first.

## What is not in Git

| Not in Git | Why | What to do |
|---|---|---|
| `.env` | Secrets | Create with `scripts/init-env.ps1` (or copy `.env.example` and set a password) |
| `data/` contents, `backups/` | Generated data and database dumps | Generate synthetic data again in the UI if needed |
| The database | Lives in a Docker volume | A new environment starts empty; migrations create the schema |
| `örnekansible.txt` | The team's own Thanos tasks; contains an internal IP | Not needed: its structure is described below and built into `ansible/` |

The structure of `örnekansible.txt`, which the role follows: one inventory host per cluster with `url`
(API address) and `get_cluster_resources_sa` (token); tasks delegated to the bastion with become; Thanos
queried per namespace because one query over all namespaces returned 504; output on `/mnt/...`; `curl -k`
(the role checks certificates instead, see `ansible/README.md`, TLS).

## Next steps, in this order

0. **Work computer: deploy the newest `main` (migrations 0009 and 0010) to NONPROD, then the
   collector.** Asked for by the user on 2026-12-23; the user approved this deployment and that it runs
   **without a database backup** (migration 0009 only adds the table `namespace_hours` and the nullable
   column `datasets.namespace_hours_pending_before`; 0010 only adds the table `namespace_lifecycles`;
   nothing stored is changed). The approval was given for 0009: confirm with the user that it covers
   0010 too before deploying. Why: the application growth page gave up after 15 s on NONPROD, and the
   namespace capacity of ADR 016 needs the new schema. The collector changes come **after** OPIP runs the
   new version (step 6 below); the user copies the two collector files into the company Ansible repo.
   1. `git pull`; check `oc whoami --show-server` and `oc project`: the cluster and project of OPIP.
   2. Look at what runs now (`oc get deploy -o wide`, `oc get is`): image names and tag of the last
      deployment. Build both images from this commit the same way as last time (backend in the cluster,
      frontend locally with `scripts\build-frontend-openshift.ps1`, see "Building the frontend outside
      the cluster" in deploy/openshift/README.md), with a **new tag** (e.g. the next patch number).
      Keep the old images for a rollback. Set the tag in `overlays/nonprod/kustomization.yaml` and
      `build/images.yaml` locally; do not commit company values.
   3. `oc delete job opip-migrate --ignore-not-found`, then apply the overlay as last time (server-side
      dry run first). `oc logs job/opip-migrate` must show `0008 -> 0009`; all pods ready.
   4. The data worker then fills the earlier hours, newest day first, between its jobs. Done when this
      shows no time in the second column:
      `oc exec opip-postgres-0 -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select name,
      namespace_hours_pending_before from datasets"'`. Until then the page shows a note that older
      measurements are still being summarised. Worker log: no errors (`oc logs deploy/opip-worker`).
   5. Ask the user to open Capacity forecast > Application growth for both clusters with 30 and 90 days
      and to report the seconds and the number of groups. Record them here (no company names). Past
      about 10 s for 90 days the next step is to calculate the groups as a job (ADR 015, addendum).
   6. Only after 3 to 5: the user copies `ansible/queries/openshift-4.yml` and
      `ansible/roles/opip_collect/library/opip_collect.py` (data contract 1.2: `namespace_created`,
      empty namespaces in the list, worker nodes with the worker role alone) into the company Ansible
      repo and syncs the AWX project. Since 2026-12-25 the creation times come from the API server
      (ADR 016 addendum): copy also `ansible/roles/opip_collect/tasks/main.yml` and
      `ansible/roles/opip_collect/defaults/main.yml`, check
      `oc auth can-i get namespaces --as=system:serviceaccount:<project>:<account>` (yes), and set
      `opip_api_ca_file` if the API certificate has another CA than the Thanos route. The run summary
      shows `creation_times` (known, api_requests, problem); problem must be empty. Check after the next run: Import history without rejected
      batches; Application growth > Namespace capacity shows "Inventory since" and the namespaces with
      creation dates, equal to `oc get namespace <name> -o jsonpath='{.metadata.creationTimestamp}'`.
      If a worker carries another role (`oc get nodes`: ROLES with more than `worker`), the cluster
      capacity steps down once at that run: register a business event for that day.
   Rollback, only if needed: set the old tag again and run `alembic downgrade 0008` with the new backend
   image first (the old backend is not ready on schema 0009 or 0010); the new tables are simply dropped.

1. **Deploy the data quality fix and node roles** (ADR 014). Probably done on 2026-12-23 with the
   application growth images (they contain both) and the two collector files; confirm with the user. Steps: back up the
   database, new backend and frontend images (migration 0007 runs with the deployment), then copy
   `ansible/queries/openshift-4.yml` and `ansible/roles/opip_collect/library/opip_collect.py` into the
   company Ansible repo and sync the AWX project. OPIP first, then the collector. Check: the cluster page
   lists control-plane and infra nodes with their role, and "All nodes" matches `oc get nodes`.
2. **Answers awaited from the user:**
   - a minimum CPU request for recommendations, e.g. 50 or 100 millicores, as a cluster setting? Today the
     lowest is 10 millicores, which is little for applications that need CPU while starting;
   - pod capacity: answered on 2026-12-20 from OPIP's node list; the allocatable pods per worker explain
     the total, no change needed.
3. **Automatic path from the bastion to OPIP:** a copy step after the collection in the AWX job (chosen by
   the user over mounting the NFS share). Not designed yet; it needs a service account that may write to
   the OPIP project only.
4. **Compare with the Console:** `ansible/README.md`, "Verifying".
5. **Validate the models on real data.** The first forecast used the seasonal naive model. Trend models
   need 14 days of history (about 2026-12-23 for the first cluster). Report honestly what so little
   history cannot prove.
6. **Test access on the real directory:** a role given to a group, a namespace-limited user, a user without
   a role. Sign-in takes over 10 seconds; `OPIP_LDAP_GROUP_BASE_DN` may shorten it.
7. **Report phase 7** with the acceptance criteria from `ROADMAP.md`, and wait for the user.

## Two computers, one repository

The user works with two Claude sessions: one on their own computer (no access to company systems) and
one on the work computer (can reach the company cluster, AWX and Nexus). The user asked both to stay in
sync. This Git repository is the only shared state; nothing is passed on outside it except what the
user copies between the two.

- Start every session with `git pull`. Finish every piece of work with a commit and `git push`, so the
  other session sees it. Small commits; never force-push; on a conflict, merge and keep both changes.
- Record what was done in the log below: date, which computer, what changed, what is open. Details go
  to their proper place (`deploy/openshift/README.md`, ADR 012, `PROJECT_STATUS.md`, `CHANGELOG.md`).
- **The repository is public.** Never commit company host names, cluster or registry addresses, internal
  IPs, Nexus URLs, tokens, user names or screenshots. Write placeholders such as `<registry route>`.
- The work computer does what needs company access; the own computer mostly writes code and docs and
  runs the local tests. Either may change code, but say in the log what changed.

### Log

- 2026-12-18, own computer: OpenShift manifests, console files (`deploy/openshift/console`), optional
  `NPM_REGISTRY` and fewer parallel npm downloads in `frontend/Dockerfile`.
- 2026-12-18, work computer: frontend image built and pushed; OPIP deployed by the user and running.
  Steps to be added here and in `deploy/openshift/README.md`.
- 2026-12-18, own computer: the AWX inventory stays untouched (clusters, `url`, token only). All OPIP
  settings are extra variables of each job template (`ansible/examples/job-template-nonprod-01.yml`).
  The user copied `collect.yml`, `queries/` and `roles/` unchanged into a folder of their Ansible repo.
- 2026-12-18, first check run on a real cluster (AWX, job template with extra variables only): the
  bastion and Thanos answered and the token worked. Every workload query failed with HTTP 422 because
  pods of a DeploymentConfig have two owners. Fixed in `ansible/queries/openshift-4.yml` (owner) and
  covered by the local test; the user copies that file into their Ansible repo again and reruns check.
- 2026-12-18, real cluster: check passed (every query returned data). First collection published the
  newest hour and 47 empty hours: Prometheus there keeps about 9 days, not 14. About 106,000 records an
  hour, 928 KB compressed per hour. Estimated OPIP database growth about 220 MB a day (87 bytes per
  value from docs/load-test.md), so the 10 GiB volume lasts about 45 days; measure after the first
  import and expand the PVC if needed. Copying to OPIP failed: become created the folders with mode
  700. The module now sets 755 on its folders (`library/opip_collect.py`); the user copies it again.
  12 values were dropped as `repeated_series`: cause not yet known.
- 2026-12-18, first import into OPIP on OpenShift: 48 batches, 106,239 values, none rejected. Copied by
  hand from the bastion with `oc rsync` through `opip-upload`. Measured after one hour of data:
  measurement tables about 9.7 MB an hour (about 92 bytes per value), so about 230 MB a day and
  about 2 GB for the 9 days Prometheus keeps; `metric_series` 9.9 MB (grows only with new series).
  The 10 GiB database volume lasts about 40 days. Open: expand the PVC, retention in OPIP (planned),
  and an automatic path from the bastion to OPIP (now copied by hand).
- 2026-12-18, decisions: AWX schedule every 15 minutes set up by the user. Volume expansion is
  available on the cluster (Expand PVC is enabled). The automatic path to OPIP will be a step after the
  collection in the AWX job (option chosen over mounting the NFS share); to be built later, not now.
- 2026-12-18, backfill done: AWX reports no missing periods. Copied by hand and imported: 339 batches,
  about 22.8 million values, none rejected (about 213 hours with data, the rest outside what
  Prometheus keeps). Measured database 2,258 MB (workload metrics 2,130 MB, about 94 bytes per value;
  series 68 MB), so about 250 MB a day. The 10 GiB volume is full in about 32 days: expand it.
  Next: model validation on real data (phase 7).
- 2026-12-18: second cluster (the active-active pair of the first) added to the same job template as
  `opip_clusters: first,second`, chosen by the user over a second template. Tested locally first: one
  job for two clusters, each with its own folder, address and records (`scripts/test-collector.ps1`).
  Both clusters: about 500 MB of database a day; expand the volume to 50 GiB.
- 2026-12-19: second cluster failed with HTTP 422 in the pod count queries: a StatefulSet pod that
  moved was reported on two nodes at once. Reproduced locally, fixed with the `pod_node` placeholder
  (one node per pod) in `ansible/queries/openshift-4.yml`; collector tests and `scripts/test.ps1` passed.
  The user copies the queries file into the company Ansible repo and syncs the AWX project.
- 2026-12-19, recorded from the work computer's report: how OPIP was deployed there (local frontend
  build packaged by a binary BuildConfig, ImageStreams `opip-backend-local` / `opip-frontend-local`,
  temporary Route, a Job meant to delete it after an hour). Now in `deploy/openshift/README.md`
  ("The first deployment") and ADR 012; the frontend path is repeatable with
  `scripts/build-frontend-openshift.ps1` (tested locally with -StageOnly and a local image run).
- 2026-12-20, from the user: the second cluster is imported into OPIP on OpenShift and both clusters are
  in the same active-active group; data arrives. Next: model validation on real data (phase 7).
- 2026-12-20, first look at real data (screenshots shown to Claude; no values kept here): request totals
  match the check run; the forecast uses the seasonal naive model (under 14 days of history); cluster-
  metric coverage was low because the periods before Prometheus' retention counted as missing: fixed in
  `app/ingestion/quality.py` (needs a new backend image; recalculated at the next import). Open
  questions to the user: the pod capacity per worker, and whether recommendations need a minimum CPU
  request (they go down to the 10-millicore floor of `round_cpu`).
  **Work computer: its working folder was not a Git clone.** Clone the repository and work only in
  the clone (`git clone`, then `git pull` at the start of every session), or nothing reaches the other
  side. Open there: check whether the Route deletion Job ran, and use the default image names or set
  `newName` before applying `overlays/nonprod` again.

- 2026-12-20, own computer: the user compared one worker with the Console and found it consistent (the
  Console's node list shows the whole machine, OPIP the containers). Asked for: capacity with worker
  nodes only, but the other nodes counted for the health of the cluster. Done (ADR 014): node metrics
  for every node with `node_role`, `cluster_nodes_total` and `cluster_nodes_ready`, role column and all-
  node chart in the cluster page, data contract 1.1, migration 0007. Tested locally (test.ps1,
  test-collector.ps1 -Update). Open: deploy, then copy the two collector files (step 1).

- 2026-12-27, own computer: remaining NS capacity (ADR 017), asked for by the user: a column of the
  capacity table on the Clusters page (groups and namespaces that still fit, request, usage or limit),
  settings, explanation and details below. No migration, no collector change. NONPROD in the meantime:
  the database PVC was recreated after a Ceph mount got stuck on one node, and the user re-imports from
  the shared folder (role mappings and cluster settings re-entered by hand). Tested locally. Open:
  deploy with the next image; the numbers need creation times, collected since 2026-12-25.
- 2026-12-25, own computer: `count(kube_namespace_created)` returned no data on NONPROD: OpenShift's
  kube-state-metrics denies `^kube_.+_created$`. The collector now reads creation times from the API
  server (get on namespaces, granted by cluster-monitoring-view), cached a day in `.namespaces.json`;
  the namespace list uses `kube_namespace_status_phase` (returns data on NONPROD). OPIP unchanged.
  Tested locally. Open: the user deploys OPIP, then copies the four collector files (step 0.6).
- 2026-12-24, own computer: namespace capacity (ADR 016), asked for by the user: creation time of every
  namespace from `kube_namespace_created` (data contract 1.2, metric `namespace_created`, empty
  namespaces included), lifecycles in `namespace_lifecycles` (migration 0010), opening and closing rates,
  namespaces that fit and the day the planning limit is reached, a panel on the Application growth page.
  Worker nodes are now those with the worker role alone (ADR 014 addendum). Tested locally. Open: deploy,
  then copy the two collector files (step 0.6).
- 2026-12-23, own computer: the application growth page failed on the NONPROD cluster ("The OPIP
  backend did not respond": the interface stops waiting after 15 s). Cause: every request read the raw
  workload points. Fix: hourly namespace totals stored at import (`namespace_hours`, migration 0009),
  group statistics in SQL, earlier hours filled by the data worker day by day. Tested locally. Open:
  deploy with the next images.
- 2026-12-22, own computer: application growth and EgressIP pools, slice 1 (ADR 015,
  `docs/application-growth.md`; the user's request file stays outside Git). Groups from namespace names
  with manual mappings, concurrent group consumption, a manual growth scenario next to the forecasts,
  EgressIP pools with versions and snapshots, permissions `growth.view` and `network.manage`, migration
  0008. Tested locally (test.ps1, smoke.ps1). Open: deploy; slices 2 and 3; measure the groups query on
  real data (it took 8 s for 90 days on synthetic data).
- 2026-12-27, own computer: synthetic data gets young application groups, so the remaining NS capacity
  shows mature and young groups locally before deployment. The local nonprod-01/02 were regenerated with
  the settings of the active dataset (rapid growth, 100 days).
- 2026-12-27, own computer: "Whole group" row for active-active groups in the capacity table: the lowest
  remaining NS capacity of the group's clusters and the bottleneck cluster (ADR 017 addendum).
- 2026-12-27, own computer: new login page with the organisation's name and logo from the deployment
  (`OPIP_BRAND_NAME`, `OPIP_BRAND_LOGO_FILE`, ConfigMap `opip-brand`; README "Login"). The nonprod
  overlay now sets `OPIP_LDAP_NESTED_GROUPS: "false"` (the user's choice, for a faster sign-in): after
  deploying, check that roles name groups their users belong to directly.

## Rules that matter most here

- The company environment may reach real clusters, AWX and company systems. Claude still does not
  connect to any of them, run playbooks against them or deploy anything without the user's explicit
  approval for that specific action. The approval above is for the team's AWX jobs only.
- Real company data is never sent to external services, and no secrets go into code, logs or Git.
- Commit and push as described in "Two computers, one repository"; never change remotes or force-push
  without approval.
- Never report a test as passed unless it ran in this environment. Results in `PROJECT_STATUS.md` are
  from the user's computer (Windows 10, Docker Desktop); run `scripts/test.ps1` once here to confirm.
- Scripts are PowerShell (`scripts/*.ps1`); on Linux use `pwsh` or run the same `docker compose`
  commands by hand.
- Reply to the user in Turkish.
