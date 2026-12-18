# ADR 002: PostgreSQL storage

Status: accepted, 2026-12-17

## Context

OPIP stores configuration, time series, forecasts and jobs. Cluster metrics are small: one series at
5-minute resolution has 105,120 points a year. Workload metrics can be thousands of times larger.

## Decision

- One PostgreSQL 17 database, changed only through Alembic migrations.
- Separate tables for cluster, node and workload metrics, because their size and queries differ.
- Tables are created in the phase that first uses them.
- Partitioning or TimescaleDB only after measurements show a need (phase 6).
- The job queue also lives in PostgreSQL.

## Consequences

- One system to back up, secure and operate.
- A PostgreSQL major upgrade needs a dump and restore or `pg_upgrade`; changing the image tag is not enough.
- Local data is on a named volume. `docker compose down` keeps it and `down -v` deletes it.
