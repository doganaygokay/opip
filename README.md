# OPIP: OpenShift Predictive Intelligence Platform

OPIP uses historical OpenShift metrics to forecast capacity and recommend resource requests. It is
decision support: it never changes a cluster.

**Current state: phase 7, local part.** The AWX playbook that collects real metrics is in
[ansible/](ansible/README.md); it has not been run against a real cluster yet.

OPIP generates synthetic metric history, imports metric files, shows
capacity history, forecasts capacity, tests its models on past data and recommends resource requests.
The interface is in English and Turkish; choose **EN** or **TR** in the top bar. See [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Requirements

Windows with Docker Desktop (Linux containers). Python and Node.js are not needed.

## Start

In PowerShell, from this folder:

```powershell
# First time only: creates .env with a random database password
powershell -ExecutionPolicy Bypass -File scripts\init-env.ps1

docker compose up -d --build
```

| What | Address |
|---|---|
| Application | http://localhost:3000 |
| API documentation (Swagger) | http://localhost:8000/docs |
| Health | http://localhost:8000/api/v1/health |
| Readiness (database, schema) | http://localhost:8000/api/v1/ready |
| PostgreSQL | `localhost:5432`, user and database `opip`, password in `.env` |

Everything is reachable from this computer only.

## First data

1. Open http://localhost:3000/synthetic, choose a scenario and the days of history, and select
   **Generate dataset**. The clusters it needs are created automatically.
2. Follow the progress on the same page. 28 days take about a minute, 365 days of two
   clusters about 15 minutes. You can keep working or close the page meanwhile.
3. See the result under **Overview**, **Clusters** and **Data quality**.

On the command line:

```powershell
docker compose exec worker python -m app.cli presets
docker compose exec worker python -m app.cli generate --scenario stable --days 28 --seed 42 --wait
```

### Exploring history

- **Overview**: share of capacity of every cluster over time.
- **Clusters**, then a cluster: CPU, memory, pods and nodes. Select a node to see its history.
- **Clusters > Compare clusters**: one metric of up to six clusters. Clusters with the same
  active-active group, set in **Cluster management**, are compared by default.

**Export CSV** downloads the stored measurements of the shown period. Times are UTC in the file and
local time in the interface.

### Forecasting

Open **Capacity forecast**, choose a cluster, a model and a horizon, and select **Calculate forecast**.
Trend models need at least 14 days of history, prediction intervals 21 days. Read the warnings.

- **Automatic choice** tests all models on your history and explains its choice for each metric. Below about 22
  days there is nothing to test, and the forecast says so.
- **Start the forecast** earlier to compare it with what was measured afterwards.

### Business events

A migration in the history looks like growth to every model. Register it under **Business events**; the
start date is enough, the effect is measured. For plans, state the expected change. Events marked as
**What-if only** count in a forecast only when you select them there.

### Model performance

Open **Model performance** and select **Start test** to see how wrong each model would have been on your
history. Good results on synthetic data say nothing about a real cluster.

### Resource optimization

Open **Resource optimization**, choose a cluster and select **Analyse workloads**. At least 7 days of workload
measurements are needed; 14 or more are better. Select a container to see its usage, the reason and the warnings.

**Export CSV** and **Export YAML** write files for review. OPIP never applies a recommendation. The figures
are freed request capacity, not money and not physical CPU.

### Importing files

Put files in the format of [DATA_CONTRACT.md](DATA_CONTRACT.md) into `data\incoming\<cluster_id>`, add
a cluster with that folder under **Cluster management**, then use **Import data**. To read from
another folder, set `OPIP_IMPORT_ROOT` in `.env`.

## Everyday commands

```powershell
docker compose ps -a              # status; opip-migrate should be "Exited (0)"
docker compose logs -f            # follow logs
docker compose logs -f backend    # one service
docker compose down               # stop; data is kept
```

`docker compose down -v` also **deletes the database**.

### Backup and restore

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1                        # into backups\
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Folder D:\opip -Keep 14
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 backups\<file>.dump
```

OPIP keeps running during a backup. A restore asks first, stops OPIP for a moment at the end, and keeps the
previous database under another name; the script prints how to delete it. Backups contain everything OPIP
stores, but not `.env` and not the files below `data\`. Nothing is backed up automatically.

## Configuration

Edit `.env`, then run `docker compose up -d`.

| Variable | Default | Meaning |
|---|---|---|
| `OPIP_FRONTEND_PORT` | 3000 | Application port |
| `OPIP_BACKEND_PORT` | 8000 | API port |
| `OPIP_POSTGRES_PORT` | 5432 | Database port |
| `OPIP_IMPORT_ROOT` | `./data/incoming` | Folder with collected metric files, mounted read only |
| `OPIP_LOG_LEVEL` | INFO | DEBUG, INFO, WARNING or ERROR |
| `OPIP_DB_PASSWORD` | generated | Set when the database is first created |

## Development

Live reload for backend, worker and frontend:

```powershell
docker compose -f compose.yaml -f compose.dev.yaml up -d --build
```

Return to the production build with `docker compose up -d --build`.

Run all checks and tests. They use a separate, disposable database:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Check the running stack, including that data survives a restart. This restarts the stack:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1
```

Measure OPIP under load, in a separate stack at http://localhost:13000. Results of phase 6 are in
[docs/load-test.md](docs/load-test.md):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\load-test.ps1 -Quick    # about four minutes
powershell -ExecutionPolicy Bypass -File scripts\load-test.ps1 -Remove   # deletes that stack and its data
```

## Troubleshooting

- **`OPIP_DB_PASSWORD is missing a value`**: run `scripts\init-env.ps1`.
- **`port is already allocated`**: change the port in `.env`.
- **`password authentication failed`**: `.env` was recreated after the database. Restore the old
  password, or delete the data with `docker compose down -v` if you do not need it.
- **A job stays at "Waiting for the worker"**: another job of the same kind is running, or its worker
  is down. Check `docker compose logs worker` (imports, synthetic data) or `docker compose logs
  analysis-worker` (forecasts, model tests, recommendations).
- **A page is slow**: `docker compose logs backend | Select-String slow_request` lists requests above 2
  seconds; `docker compose logs postgres` shows statements above 5 seconds.
- **Real data shows as out of date**: data counts as stale when it is older than two imports or three
  measurements plus two collection periods (2 hours 30 minutes with hourly periods and imports every 15 minutes). Check the AWX
  schedule and the shared folder.
- **A cluster cannot be deleted**: it still has data. Delete its synthetic datasets first. Clusters with
  real data can only be disabled.
- **"System problem" in the interface**: run `docker compose ps -a` and check the logs of the
  container that is not healthy.

## Documentation

[Specification](PROJECT_CONTEXT.md), [status](PROJECT_STATUS.md), [roadmap](ROADMAP.md),
[architecture](ARCHITECTURE.md), [data contract](DATA_CONTRACT.md),
[statistical models](STATISTICAL_MODELS.md), [test plan](TEST_PLAN.md),
[load test](docs/load-test.md), [AWX collection](ansible/README.md), [decisions](docs/adr/), [changelog](CHANGELOG.md)
