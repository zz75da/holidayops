-- Schemas of the `holidayops` database and who owns them (run as superuser, idempotent).
--
--   ops, audit   FastAPI / Alembic (api_owner)      business data, append-only audit log
--   backoffice   Django (backoffice_app)            users, sessions, Django migrations
--   raw          ingestion (ingest_rw)              files and API payloads as received
--   staging      dbt (dbt_rw)                       cleaned models
--   marts        dbt (dbt_rw), read by Metabase     reporting tables
--
-- Table-level grants on ops are explicit in Alembic migrations: no default privileges on
-- ops, so a new table (possibly sensitive) is never readable by another role by accident.

REVOKE ALL ON SCHEMA public FROM PUBLIC;
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format(
        'GRANT CONNECT ON DATABASE %I TO api_owner, backoffice_app, ingest_rw, dbt_rw, metabase',
        current_database()
    );
END
$$;

CREATE SCHEMA IF NOT EXISTS ops AUTHORIZATION api_owner;
CREATE SCHEMA IF NOT EXISTS audit AUTHORIZATION api_owner;
CREATE SCHEMA IF NOT EXISTS backoffice AUTHORIZATION backoffice_app;
CREATE SCHEMA IF NOT EXISTS raw AUTHORIZATION ingest_rw;
CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION dbt_rw;
CREATE SCHEMA IF NOT EXISTS marts AUTHORIZATION dbt_rw;

GRANT USAGE ON SCHEMA ops TO backoffice_app, dbt_rw;
GRANT USAGE ON SCHEMA raw TO dbt_rw;
GRANT USAGE ON SCHEMA marts TO metabase;

ALTER DEFAULT PRIVILEGES FOR ROLE ingest_rw IN SCHEMA raw GRANT SELECT ON TABLES TO dbt_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE dbt_rw IN SCHEMA marts GRANT SELECT ON TABLES TO metabase;
