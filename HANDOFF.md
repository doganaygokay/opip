# Handoff: continuing OPIP in the company environment

Written 2026-12-18, when the project moved from the user's own computer to Git and the company
environment. Read this first, then `CLAUDE.md` and `PROJECT_STATUS.md`. Keep this file current: when a
step below is done, mark it and add what came out of it.

## Where the project stands

- Phases 0 to 6 are finished and accepted (version 0.7.0). Phase 7 (AWX and real data) is in progress.
- The local part of phase 7 is done and tested: the AWX role in `ansible/`, the queries in
  `ansible/queries/openshift-4.yml`, and OPIP's import of what the role publishes. Nothing has run
  against a real cluster yet. Test results and their dates are in `PROJECT_STATUS.md`.
- The user approved (2026-12-18) that their team creates the AWX job templates for `nonprod-01` and
  `nonprod-02`, runs `opip_mode: check`, and then starts the collection. The team does this, not Claude.
- Workloads are collected for namespaces matching `-(dev|test|uat|preprod)$`. Applications run only on
  worker nodes. The shared folder is `/mnt/opip/` on the bastion of every cluster.
- OpenShift manifests are ready in `deploy/openshift` (ADR 012, guide in its README): every service
  in its own pod with one container, restricted SCC rules, no Route until there is a login. Tested on a
  local k3s (`scripts/test-openshift.ps1`, 9 of 9 checks). On 2026-12-18 the user deployed them from
  the web console into their development project on a company test cluster. Backend, database and
  schema report "Working". The backend image was built in the cluster. The frontend build failed there
  (npm downloads timed out, no npm repository in the company Nexus), so the Claude session on the work
  computer built the frontend image there and pushed it. How exactly is still to be recorded (see
  "Two computers, one repository"). A temporary Route exists; the app has no login yet, so it must be
  restricted to the user's IP or removed. If asked to help, follow `deploy/openshift/README.md` step by
  step and get approval for every `oc` command that changes the cluster. Check
  `oc whoami --show-server` and `oc project` first.
- **Login (0.8.0, 2026-12-19, ADR 013).** OPIP now signs users in against the company directory and
  gives permissions through roles assigned to directory groups (Settings > Access control). On OpenShift
  the directory settings go into the Secret `opip-auth` (keys in `deploy/openshift/README.md`, "Login");
  the user's own administrator user name goes only into `OPIP_AUTH_ADMIN_USERS` there, never into Git.
  The NONPROD overlay brings the Route `opip`. **0.8.0 is deployed (2026-12-19)** by the work-computer
  session: images tagged 0.8.0 (0.7.0 kept), migration 0006, Route with HTTPS, the user signed in. The
  LDAP timeout had to go to 30 seconds (nested-group search about 12 s). Open there: test a role given to
  a group, a namespace-limited user and a user without a role; try `OPIP_LDAP_GROUP_BASE_DN` to make
  sign-in faster; delete the temporary Route `opip-temporary-access` if it still exists.
- The token is the existing inventory variable `get_cluster_resources_sa` unless the user decides on the
  separate read-only account in `ansible/awx/service-account.yml` (open question).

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

1. **Small addition (next).** The user will describe a small addition before phase 7 continues. Before
   building it: restate it, check it against `PROJECT_CONTEXT.md` and the current phase, and ask if its
   scope is unclear. Build it by the conventions in `CLAUDE.md` (tests, both languages, docs,
   `CHANGELOG.md`, `PROJECT_STATUS.md`). Then return to step 2. Do not start other phases.
   If the user deploys to OpenShift meanwhile, help with `deploy/openshift/README.md`; findings from the
   first deployment (builds, Route, router labels, quota) go into that README and ADR 012.
2. **Check output.** The team runs `opip_mode: check` per cluster. Ask the user for the job output
   (`without_data`, `namespaces`, `split_queries`, the per-metric totals). Compare the totals with the
   OpenShift Console as in `ansible/README.md`, "Verifying", and fill in `docs/metric-validation.md`.
   If a query is wrong, correct `ansible/queries/openshift-4.yml`, run `scripts/test-collector.ps1 -Update`,
   and give the user the changed file.
3. **First collection.** The team schedules the job every 15 minutes. Prometheus keeps about 15 days, so
   this should not wait.
4. **Import.** The user copies `/mnt/opip/<cluster_id>/` to `data/incoming/<cluster_id>/` (or sets
   `OPIP_IMPORT_ROOT` to wherever the files are). Add the folder as the local source of the real cluster
   in OPIP and import. Check data quality and staleness. Real clusters must not be the synthetic ones:
   synthetic and real data never mix.
5. **Validate the models on real data** (phase 7 task): model tests and forecasts on the real history,
   results honestly reported, including where two weeks are too little.
6. **Report phase 7** to the user with the acceptance criteria from `ROADMAP.md`, and wait. Phase 8 does
   not start without the user.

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
