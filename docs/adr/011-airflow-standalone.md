# ADR 011: Airflow 3 `standalone` in one container (local only)

**Status:** Accepted (phase 1), implemented in phase 4

## Context

The data profile must fit next to PostgreSQL in ~10 GB. Airflow 3 needs an api-server, a
scheduler, a dag-processor **and a triggerer** (deferrable operators).

## Decision

Locally, one container runs `airflow standalone` with LocalExecutor and the `airflow`
database of the shared PostgreSQL. `standalone` starts api-server, scheduler, dag-processor and
**triggerer**; the container healthcheck verifies the triggerer is alive
(`airflow jobs check --job-type TriggererJob`). DAGs contain no business logic: they call
`holidayops_core` functions or API endpoints.
**Production would run each component separately** (own containers/pods, CeleryExecutor or
KubernetesExecutor, separate metadata DB, secrets backend) for isolation, scaling and
independent restarts; `standalone` is explicitly a development mode.

## Consequences

+ ~1.2 GB RAM instead of ~2.5 GB.
- Not representative of a production topology (documented here and in the README).
