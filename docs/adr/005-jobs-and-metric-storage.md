# ADR 005: Job queue and metric storage

Status: accepted, 2026-12-17. The single worker was replaced by ADR 010, which also decides about partitions.

## Context

Generating and importing a year of data takes minutes, so it cannot run inside a web request. A
year of two small clusters has about 12 million measurements.

## Decision

- Jobs are rows in PostgreSQL, taken by one worker process. No Redis, RabbitMQ or Celery.
- Measurements are stored in three narrow tables (cluster, node, workload) that refer to
  `metric_series` for the name and labels.
- Plain PostgreSQL without TimescaleDB or partitions.

## Alternatives

- **Celery with a broker:** one more stateful service to operate and secure for a few jobs an hour.
- **One wide table per level:** smaller, but every new metric needs a migration, and a missing value
  looks the same as a metric that does not exist.
- **Labels in every row:** several times larger.
- **No foreign key on measurements:** imports would be about 30% faster, but a defect could leave
  measurements without a series.

## Consequences

- Imports store 9,000 to 12,000 measurements per second on the development computer. A year of two
  clusters needs 20 to 25 minutes; a regular import needs seconds.
- Jobs wait for each other. A long generator run delays an automatic import.
- Partitioning or downsampling is considered in phase 6, if measurements show a need.
