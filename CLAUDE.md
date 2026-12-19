# OPIP: instructions for Claude Code

OPIP (OpenShift Predictive Intelligence Platform) forecasts cluster capacity and recommends
resource requests from historical metrics. It runs locally on Docker Desktop for now.

Reply to the user in Turkish. Write code, identifiers, comments and documentation in English.
UI text exists in English and Turkish, always both (see Conventions).

## Read first

- `HANDOFF.md`: where the work stands and the next steps in order. Read at session start, before anything else.
- `sync/`: messages between the Claude sessions on the user's two computers. At session start, after
  `git pull`, read the other side's file and handle its OPEN entries; after pushing work, add an entry to
  your own file. Rules in `sync/README.md`.
- `PROJECT_STATUS.md`: current phase, known issues, pending decisions. Read at session start.
- `PROJECT_CONTEXT.md`: the full specification and the final word on scope. Read the sections for the task.

Read when relevant: `ROADMAP.md` (phases, acceptance criteria), `ARCHITECTURE.md`,
`DATA_CONTRACT.md` (files and import), `STATISTICAL_MODELS.md` (formulas, assumptions),
`TEST_PLAN.md`, `docs/adr/` (why decisions were made).

## Hard limits

- Do not connect to a real OpenShift cluster, AWX or company system, and do not deploy outside
  this computer, without the user's explicit approval.
- Ask before destructive database operations. `docker compose down -v` deletes all data.
- Work on the current phase only. When it is finished, report and wait.
- Never show invented numbers as results. Mark unbuilt features as planned.
- Never report a test as passed unless it ran.
- Synthetic and real data must never mix. Models must never read synthetic ground truth.
- Missing metrics are missing, not zero.
- No secrets in code, logs or Git. No Docker socket mounts.

## Commands (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\init-env.ps1   # once: creates .env
docker compose up -d --build --wait                             # start
powershell -ExecutionPolicy Bypass -File scripts\test.ps1       # lint, types, all tests
powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1      # end to end; restarts the stack
docker compose -f compose.yaml -f compose.dev.yaml up -d --build --wait   # live reload
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1     # saves the database; see restore.ps1
powershell -ExecutionPolicy Bypass -File scripts\load-test.ps1 -Quick   # separate stack; -Remove deletes it
powershell -ExecutionPolicy Bypass -File scripts\test-collector.ps1   # AWX playbook against local Prometheus
powershell -ExecutionPolicy Bypass -File scripts\test-openshift.ps1   # OpenShift manifests on a throwaway k3s
```

New migration, then review the generated file:

```powershell
docker compose run --rm -v "${PWD}/backend/migrations:/srv/migrations" --user 0 migrate alembic revision --autogenerate --rev-id 0006 -m "describe change"
```

Dependencies are pinned. After editing `backend/pyproject.toml` run `uv lock`; after editing
`frontend/package.json` run `npm install --package-lock-only`. Commit the lock file.

## Conventions

- Backend: routes in `api/v1` stay thin, queries go in `repositories`, logic in `services`.
  Synchronous SQLAlchemy; `mypy --strict` and `ruff` must pass.
- Every schema change is an Alembic migration. A test compares models with migrations.
- Frontend: server state through TanStack Query hooks in `src/hooks`; colours only through the
  tokens in `src/index.css`. `observed` and `forecast` are reserved for data, `series-1` to `series-6` for
  chart lines in that order. Chart mapping belongs in `src/utils/charts.ts`, tested without drawing.
- UI text: English inside `t("...")`, `plural()` or `<Rich>`, and its Turkish in `src/i18n/tr.ts`. Backend
  messages that users see stay English and get a template in `src/i18n/messages.tr.ts`. Format numbers and
  dates only with `src/utils/format.ts`. See ADR 009.
- Long work runs as a job (`app/workers`): data jobs in `worker`, calculations in `analysis-worker` (ADR 010).
  Handlers must be safe to repeat.
- File format and metric catalog: `app/ingestion/contract.py`, `catalog.py` and `DATA_CONTRACT.md`
  change together.
- The AWX collector (`ansible/`) uses only the Python standard library. Its queries are in
  `ansible/queries/openshift-4.yml`; after changing them run `scripts\test-collector.ps1 -Update`.
- Show the SYNTHETIC badge wherever synthetic data appears; never add it to real data.
- OpenShift manifests are in `deploy/openshift` (ADR 012): one container per pod, no root. After changing
  them or the images, run `scripts\test-openshift.ps1` and regenerate `deploy/openshift/console/2-app.yaml`
  (`kubectl kustomize deploy/openshift/overlays/nonprod`, keep its two header lines). Never run `oc` or `kubectl` against a real cluster
  without the user's approval; the default kubeconfig of this computer may point at one.
- Pages and their planned phase are defined in `frontend/src/layouts/navigation.ts`.
- Add a dependency only when the current phase uses it.

## After each significant change

Update `PROJECT_STATUS.md` and `CHANGELOG.md`. Record hard-to-reverse decisions as an ADR.
