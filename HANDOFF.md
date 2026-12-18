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
  local k3s (`scripts/test-openshift.ps1`, 9 of 9 checks), not yet deployed. The user deploys them; if
  asked to help, follow `deploy/openshift/README.md` step by step and get approval for every `oc`
  command that changes the cluster. Check `oc whoami --show-server` and `oc project` first.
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

## Rules that matter most here

- The company environment may reach real clusters, AWX and company systems. Claude still does not
  connect to any of them, run playbooks against them or deploy anything without the user's explicit
  approval for that specific action. The approval above is for the team's AWX jobs only.
- Real company data is never sent to external services, and no secrets go into code, logs or Git.
- Commit only when the user asks; never change remotes or force-push without approval.
- Never report a test as passed unless it ran in this environment. Results in `PROJECT_STATUS.md` are
  from the user's computer (Windows 10, Docker Desktop); run `scripts/test.ps1` once here to confirm.
- Scripts are PowerShell (`scripts/*.ps1`); on Linux use `pwsh` or run the same `docker compose`
  commands by hand.
- Reply to the user in Turkish.
