# ADR 002: One PostgreSQL instance, several databases

**Status:** Accepted (phase 1)

## Context

The target machine has 16 GB RAM, of which ~10 GB go to the WSL2 VM. Airflow and Metabase
each need a metadata database.

## Decision

One `postgres:16-alpine` container hosting three databases: `holidayops` (business:
schemas `ops`, `audit`, `backoffice`, `raw`, `staging`, `marts`), `airflow`, `metabase`.
The pytest database is a separate throwaway container on tmpfs (`docker-compose.test.yml`).

## Consequences

+ ~40 MB RAM instead of three PostgreSQL processes.
- Shared failure domain; acceptable for a local demo. Production would split them (managed
  instance for business data, separate metadata stores).
