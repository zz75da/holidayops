# ADR 003: Least-privilege database roles

**Status:** Accepted (phase 1)

## Context

The responsibility rules (FastAPI owns `ops`; Django only reads; dbt reads raw/ops and writes
staging/marts) and the health-data rule should not depend on developer discipline alone.

## Decision

One login role per component: `api_owner` (owns `ops`, `audit`), `backoffice_app` (owns
`backoffice`, SELECT on selected `ops` tables), `ingest_rw` (`raw`), `dbt_rw` (reads `raw`/`ops`,
owns `staging`/`marts`), `metabase` (reads `marts`), `airflow`.
**No default privileges on `ops`**: Alembic migrations grant SELECT table by table. Never
granted to anyone: `traveller_health`, `request_health`, `inbound_email` (health data, raw
emails), `service_account` (key hashes), `audit.event`.
Bootstrap SQL lives in `infra/postgres/bootstrap/` and is shared by the container init script
and the test fixture, so tests run against the real grants.

## Consequences

+ `tests/integration/test_database_security.py` proves Django's role cannot read health data,
  write business tables or create objects in `ops`.
- Every new table needs an explicit grant decision in its migration (intended).
