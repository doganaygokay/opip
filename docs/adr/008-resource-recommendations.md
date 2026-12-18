# ADR 008: Resource recommendations

Status: accepted, 2026-12-17.

## Context

Requests that are too high block capacity, and requests that are too low make containers slow or get
them killed. The two mistakes do not cost the same, and CPU and memory fail differently. OPIP sees
measurements only: no HorizontalPodAutoscaler, no JVM heap setting and no release dates.

## Decision

- One recommendation per container, with separate rules for CPU and memory. Thresholds are constants in
  `app/analytics/rightsizing/engine.py` and are described in `STATISTICAL_MODELS.md`.
- The basis is the busiest replica, because one request applies to every replica.
- "No recommendation" is a result with a reason. Doubtful cases are not reduced, or are flagged.
- A lower memory limit is shown but never exported. A CPU limit is never lowered.
- A gain is request capacity: (request - recommendation) x average number of replicas. It is never called
  a saving of money or of physical CPU.
- One stored run per cluster and dataset. A new analysis replaces it, so totals never mix two policies.
- OPIP writes files for a person to review. It has no client for a cluster and no credentials. High risk
  changes are left out of the YAML unless they are requested.

## Consequences

- Autoscaling is inferred from frequent changes of the replica count, so a quiet autoscaler is missed.
- Earlier runs cannot be compared with each other.
- Thresholds are initial values. They need a review with real data in phase 7.
- The YAML is a patch per workload. Teams that use Helm or GitOps have to carry the values over.
