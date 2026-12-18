# ADR 010: Two workers, and no partitions yet

Status: accepted, 2026-12-18. Replaces the single worker of ADR 005 and settles its question about partitions.

## Context

ADR 005 chose one worker process and plain tables, and left partitioning to the measurements of phase 6
(`docs/load-test.md`). Under load, a forecast of three seconds waited for a generation of twenty minutes.
With 108 million measurements, reading, importing and deleting stayed fast.

## Decision

- Two worker containers from one image. `worker` imports, generates and deletes data. `analysis-worker`
  calculates forecasts, model tests and recommendations. Each takes one job at a time.
- The analysis worker has no access to the data folders.
- An analysis reads one database snapshot, because data can now change while it runs. If data was deleted
  meanwhile, the job fails with an explanation and stores nothing.
- The tables are not partitioned, and measurements keep their foreign key to `metric_series`.

## Alternatives

- **Several jobs at once in one process:** Python would let the calculations slow each other and the imports.
- **More workers of each kind:** possible, since jobs are claimed with `SKIP LOCKED`, but nothing measured needs it.
- **Partitions by month:** deleting old data would be immediate instead of 7 seconds per cluster and month.
  But the primary key and every query of a whole history would have to visit each partition, and partitions
  must be created in advance.
- **No foreign key:** the check costs about 2 seconds per 60,000 inserted rows. It is kept because correct data is
  worth more than a faster import.

## Consequences

- One more container, with about 210 MB of memory.
- Two analyses still wait for each other.
- Reconsider partitions together with the retention policy (phase 9), or when one cluster stores more than
  about 100 million measurements a year.
