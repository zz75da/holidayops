-- Cluster-level login roles, one per component (see docs/adr/003-database-roles.md).
-- Placeholders __X_PASSWORD__ are substituted at bootstrap (initdb script or test fixture).
-- Idempotent: safe to run again, it only resets passwords.

DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['api_owner', 'backoffice_app', 'ingest_rw', 'dbt_rw', 'metabase', 'airflow']
    LOOP
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE', r);
        END IF;
    END LOOP;
END
$$;

ALTER ROLE api_owner PASSWORD '__API_DB_PASSWORD__';
ALTER ROLE backoffice_app PASSWORD '__BACKOFFICE_DB_PASSWORD__';
ALTER ROLE ingest_rw PASSWORD '__INGEST_DB_PASSWORD__';
ALTER ROLE dbt_rw PASSWORD '__DBT_DB_PASSWORD__';
ALTER ROLE metabase PASSWORD '__METABASE_DB_PASSWORD__';
ALTER ROLE airflow PASSWORD '__AIRFLOW_DB_PASSWORD__';
