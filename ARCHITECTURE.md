# Architecture

Describes what exists today. Planned parts are marked with their phase.

## Overview

```text
Browser --> opip-frontend (nginx, :3000) --/api/--> opip-backend (FastAPI, :8000) --> opip-postgres
                 static React build                                  ^
                                                opip-migrate (Alembic, runs once, exits)
                                                                     |
              data/incoming (read only), data/synthetic --> opip-worker (imports, generator)
                                                opip-analysis-worker (forecasts, tests, advice)
```

| Container | Image base | Runs as | Purpose |
|---|---|---|---|
| `opip-frontend` | nginx-unprivileged | UID 101 | Serves the UI, proxies `/api/` |
| `opip-backend` | python-slim | UID 10001, GID 0 | REST API |
| `opip-migrate` | same build as backend | UID 10001, GID 0 | Applies migrations, then exits with 0 |
| `opip-postgres` | postgres-alpine | UID 70 | Data store, named volume |
| `opip-worker` | same build as backend | UID 10001, GID 0 | Runs jobs: imports, data generation and deletion |
| `opip-analysis-worker` | same build as backend | UID 10001, GID 0 | Runs jobs: forecasts, model tests, recommendations. No data folders |

The browser talks to one origin, so there is no CORS configuration.

## Backend

```text
app/main.py           application factory, lifespan, error handlers
app/api/v1/           routes: validation and HTTP only
app/services/         logic
app/repositories/     database queries
app/models/           SQLAlchemy models
app/schemas/          Pydantic response models
app/core/             settings, logging, engine, request middleware
migrations/           Alembic
app/ingestion/        file contract, validation, importer, data quality
app/synthetic/        generator: parameters, scenarios, simulation, file writer
app/analytics/        forecasting and rightsizing formulas, without HTTP or database
app/workers/          job queue, job handlers, worker process
app/cli.py            generator on the command line
```

- **Synchronous by design.** FastAPI runs the routes in a thread pool. Analytics is CPU-bound and
  runs in the worker, so async database access would add complexity without a benefit.
- **`/health` and `/ready` differ.** Health means the process is alive and ignores the database, so
  a database outage does not cause pointless restarts. Ready checks the connection and that the
  schema revision equals the newest migration in the image; it returns 503 with details otherwise.
- **Errors.** Database outages return 503 and unexpected errors return 500, both without internals.
- **Logging.** One JSON object per line on stdout with a request ID, which is returned in
  `X-Request-ID`. Query strings are not logged. Successful probes are logged at DEBUG,
  requests above 2 seconds (`slow_request`) and answers from 500 on as WARNING. PostgreSQL logs statements above 5 seconds.

## Frontend

React, TypeScript, Vite, React Router, TanStack Query and Tailwind CSS.

- Forms use React Hook Form with zod schemas in `utils/`. They give quick feedback; the backend
  validates everything again and its message is shown.
- While a job is active the UI asks for its progress every second, and reloads data when it ends.
- Charts use ECharts, loaded on demand. `utils/charts.ts` turns an API response into chart options
  without drawing, so the mapping is tested without a canvas. Every chart has a table of figures.
- Chart filters live in the address. Lines use the colors `series-1` to `series-6`, which were checked
  for color blindness, so one chart shows six clusters at most.
- The interface is in English and Turkish. The English text is the key (`t("...")` in `src/i18n`); messages
  of the backend are translated by template. The choice is stored in the browser. See ADR 009.
- `layouts/navigation.ts` is the single definition of the menu. An item with `planned` renders a
  page saying what it will do and in which phase. Replace it with a real route when built.
- Types in `types/api.ts` mirror the backend schemas by hand.
- Fonts are bundled. The UI makes no external requests, which the content security policy enforces.

## Database

PostgreSQL 17, all timestamps `timestamptz` in UTC.

| Table | Contents |
|---|---|
| `cluster_groups`, `clusters` | Configuration, including data source, schedule and thresholds |
| `datasets` | One per generator run, and one per cluster for its real data |
| `metric_series` | Metric name and labels, once per dataset and cluster |
| `cluster_metrics`, `node_metrics`, `workload_metrics` | Timestamp, value, series, batch |
| `import_batches`, `imported_files` | Import history, with reasons and samples of invalid lines |
| `data_quality_results` | Completeness for each cluster, dataset and level |
| `forecasts`, `forecast_series`, `forecast_points` | Runs, results of each metric, hourly values with intervals |
| `business_events` | Registered events and what-if events, with their expected change |
| `backtests`, `backtest_results` | Chosen models with reasons; errors of each model and horizon |
| `optimization_runs`, `recommendations` | Policy of the analysis; advice and statistics per container |
| `jobs` | Queue, progress and results |

- Points use about 95 bytes each, including the index (measured). Their primary key
  `(series_id, timestamp)` makes duplicates impossible and serves the queries of one series.
  There are no partitions: see ADR 010 and `docs/load-test.md`.
- `clusters.active_dataset_id` names the dataset that is shown. Other datasets stay stored.
- **Differences from the specification:** data sources are columns of `clusters`, because each
  cluster has exactly one, and metric definitions are a catalog in code, because the importer must
  know their units and labels anyway.

Migrations run in one transaction under an advisory lock, so concurrent runs are safe. The backend
and worker start only after `opip-migrate` succeeds.

## Metric history

`GET /api/v1/metrics/history` returns several metrics of one to six clusters on one time axis.
`/metrics/export` streams the same selection as CSV with the stored measurements, not bucketed.

- PostgreSQL groups measurements into buckets aligned to UTC. The smallest bucket size that keeps the
  answer within the requested number of points is used; it is never finer than the measurements.
- Each bucket has average, minimum and maximum. A bucket without measurements is `null` and the chart
  shows a gap.
- Average, lowest, highest and latest in `statistics` come from single measurements, not from buckets.
- `a/b` is the ratio of two metrics. It is calculated per timestamp before averaging, and only where
  both were measured.
- A period is counted back from the newest data, not from the current time.
- Real and synthetic clusters in one request are refused.

## Forecasts

`POST /api/v1/forecasts` queues a job. The worker reads hourly averages from the active dataset, forecasts
five metrics and stores the run in one transaction. Repeating the job replaces its result.

- `app/analytics/forecasting` holds the formulas and takes plain arrays. `services/forecasts.py` connects
  it to the database. The formulas are in `STATISTICAL_MODELS.md`.
- A forecast belongs to a dataset and is deleted with it. It stays valid when another dataset is shown.
- The model itself (level, growth, weekly pattern) is stored too, so the fitted line is recalculated
  when the chart is read instead of being stored for the whole history.
- Nodes are calculated only when CPU, memory and pods are all known.
- With the automatic model, each metric gets its own model from tests on the history before the forecast.
  The reason is stored.
- A forecast can start up to 180 days before the newest data. It then uses nothing measured later, and
  is compared with those measurements. Every stored forecast is compared with data that arrives later.
- The events that a forecast used are copied into it, so later changes to events do not alter it.

## Business events

An event belongs to a cluster and a dataset, so events of synthetic data never reach real data.

- `analytics/forecasting/events.py` knows three shapes: pulse, step and ramp, optionally repeated.
  `services/events.py` translates registered events into them.
- What-if events are used only by forecasts that name them.
- `GET /events/suggestions` lists unusual days. It never registers or corrects anything.
- Measurements are never changed. Nothing stores an adjusted history; the effect is part of the model.

## Backtests

`POST /api/v1/models/performance` queues a job that tests all models on five metrics and six horizons. It
takes about 45 seconds per cluster for 90 days of history.

- The function that makes a forecast receives only the measurements before its start, as a slice of the
  array. It cannot see later values, or events that had not started.
- The stored result is a summary for each model and horizon, with one line per test.
- Forecasts do not read stored backtests. The automatic choice repeats the test for its own horizon,
  history and events, so it never depends on an outdated result.

## Resource recommendations

`POST /api/v1/optimization/runs` queues a job that reads the stored workload measurements of one cluster,
analyses each container and stores the result in one transaction. It replaces the previous run of the same
cluster and dataset.

- `analytics/rightsizing/engine.py` holds the rules and takes plain arrays. They are described in
  `STATISTICAL_MODELS.md`. `services/optimization.py` connects it to the database and writes the exports.
- Totals are sums over the stored recommendations with the same filters as the table and the CSV file.
  Real and synthetic clusters in one selection are refused.
- `export.yaml` contains patches for one cluster, as text. There is no code that connects to a cluster.

See ADR 008.

## Jobs

Two workers take jobs from the `jobs` table with `FOR UPDATE SKIP LOCKED`, one at a time each: `worker` for
data, `analysis-worker` for calculations, so a forecast never waits for an import. They report progress and a
heartbeat.

- **Stop:** the job goes back to the queue and continues after the start.
- **Crash or lost database connection:** after 60 seconds without a heartbeat the job is queued again, three attempts at most.
- An analysis reads one database snapshot. If its data is deleted meanwhile, it fails with an explanation
  and stores nothing.
- Batches that were already imported are skipped, so repeating a job adds nothing.
- A unique key prevents two active jobs for the same cluster or dataset.
- Finished jobs are deleted after 30 days. Datasets and import history are kept.

The data worker also queues automatic imports for clusters whose interval has passed. See ADR 005 and 010.

## Metric collection (phase 7)

```text
Thanos Querier of each cluster --HTTPS, token--> AWX job template per cluster (ansible/collect.yml)
                                                   |  opip_collect module on the cluster's bastion,
                                                   |  standard library only
                                                   v
                                    /mnt/opip/<cluster_id>/manifests, metrics   (shared folder)
                                                   |
                                                   v
                                    OPIP importer (OPIP_IMPORT_ROOT, read only)
```

The playbook publishes one batch per hour and fills gaps of the last 14 days by itself. It reads the
existing inventory (`url`, `get_cluster_resources_sa`), runs the module on the bastion where `/mnt/opip`
is mounted, and asks workload metrics per group of namespaces, splitting a group that times out. PromQL is in
`ansible/queries/openshift-4.yml`. OPIP contains no code that contacts a cluster or AWX. See ADR 011 and
`ansible/README.md`.

## File ingestion

Files transport data; the UI never reads them. Synthetic and real data use the same files and the
same importer, described in `DATA_CONTRACT.md`.

- Cluster folders must be inside one mounted, read-only root (`OPIP_IMPORT_ROOT`). Symlinks are
  resolved before checking that a path is inside it.
- Files are checked and parsed from the same open handle, so they cannot be exchanged in between.
- Manifests that were processed and not written since are skipped without reading, so a folder with
  years of hourly batches costs little.
- Points are copied into a temporary table and inserted from there, one transaction per batch.
  Duplicates are removed by a query before inserting, which is about twice as fast as `ON CONFLICT`.

## Synthetic data

The generator simulates workloads, nodes and their events, writes one batch per cluster and week,
and starts the importer on them. The same parameters, seed and end time give identical files.

Synthetic and real data are kept apart at four points: the manifest names its source, the importer
refuses a source that does not match the cluster, every dataset has a kind, and a cluster with data
cannot change between synthetic and real. Ground truth goes to `data/ground_truth`, which only the
worker can write and nothing reads.

## Security

- Ports bind to `127.0.0.1`. Locally there is no login (`OPIP_AUTH_MODE=none`), so do not publish
  them more widely.
- On NONPROD and PROD users sign in against the company directory (ADR 013). Sessions are server side
  (HttpOnly cookie, hashed token in `auth_sessions`). Every route declares a permission
  (`app/auth/dependencies.py`, `Require`); the permission's cluster scope is added to every ORM query
  that touches clusters (`limit_to_scope`, a `do_orm_execute` hook), and namespace scope to the
  recommendation queries. Roles, their groups, users and the audit log are in `auth_*` and
  `audit_events`.
- All containers run without root, without Linux capabilities and with `no-new-privileges`. The
  backend and worker have a read-only filesystem apart from their data folders.
- Requests with an unknown `Host` header, and changes requested by other websites, are refused. This
  protects the API from pages opened in the same browser.
- The database password is generated into `.env`, which Git ignores. There is no default.
- PostgreSQL shares a network with the backend and worker but not with the frontend.

## Deployment

- `compose.yaml`: production builds, used locally.
- `compose.dev.yaml`: override with source mounts and live reload.
- `compose.load.yaml`: separate project for load tests, with its own ports, database and folders.
- `compose.test.yaml`: separate project with an in-memory database.
- `deploy/openshift`: Kustomize manifests for OpenShift, one container per pod (ADR 012). PostgreSQL
  as a StatefulSet, backend, both workers and frontend as Deployments, migrations as a Job; volumes
  `opip-incoming` (import folder, read only for the application) and `opip-work` (synthetic data and
  ground truth, data worker only); network policies; a Route with edge TLS behind the login (since 0.8.0). All images run
  under an arbitrary UID with GID 0. nginx resolves the backend by exact name, so
  `OPIP_BACKEND_UPSTREAM` is the fully qualified service name there.

## Backup

`scripts\backup.ps1` writes a compressed `pg_dump` while OPIP runs and checks the file. `scripts\restore.ps1`
restores into a new database and then exchanges the names, so a damaged file never touches the present data. If
OPIP does not start with the restored database, the names are exchanged back.

## High availability (phase 10)

Frontend and backend hold no state and can be replicated. PostgreSQL must keep a single writer; two
independently writable databases are ruled out. Failover, replication and job locking across
clusters need their own ADR and the user's approval.
