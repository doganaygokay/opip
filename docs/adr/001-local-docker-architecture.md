# ADR 001: Local Docker architecture

Status: accepted, 2026-12-17

## Context

OPIP runs on one Windows computer for a long time before it reaches OpenShift. It must start with one
command and must not need a redesign later.

## Decision

- Docker Compose with a frontend, a modular backend and PostgreSQL. No microservices.
- Migrations run in a one-shot container instead of at backend start. This matches the migration
  job planned for OpenShift and keeps several backend replicas from migrating at once.
- nginx proxies `/api/`, so the browser sees one origin.
- The worker container is added in phase 1 with the first background job.
- Images run without root and under an arbitrary UID from the start.

## Consequences

- `docker compose ps -a` shows `opip-migrate` as exited with code 0. This is expected.
- `.env` must exist before the first start; a script creates it.
