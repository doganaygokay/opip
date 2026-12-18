# ADR 003: File-based ingestion

Status: accepted as a direction, 2026-12-17. The format is a draft until phase 1.

## Context

Real data will be collected by AWX and written to a shared Linux server. OPIP has no access to the
clusters. Until then all data is synthetic.

## Decision

- Files are the only way metrics enter OPIP. The synthetic generator writes the same files as AWX
  will, and both pass through the same importer.
- Gzip-compressed JSON Lines with one manifest per batch. The manifest is written last, so its
  presence means the batch is complete.
- Duplicates are prevented by batch ID, file checksum and a unique key on each measurement.

## Alternatives

- Querying Thanos from OPIP: needs cluster credentials and network access in the application.
- CSV: labels do not fit well and types are lost. May be added for manual imports.
- Parquet: smaller and faster, but harder to inspect and to write from Ansible. Revisit in phase 6.

## Consequences

- Moving to real data changes the producer, not the importer or the analytics.
- Data is as fresh as the last batch, so the UI must always show its age.
