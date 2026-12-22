#!/bin/sh
# Runs once, on the first start of an empty PostgreSQL volume.
# Creates the component roles, the three databases and the schemas of `holidayops`.
# Passwords come from the container environment (generated into .env by `tasks init-env`;
# alphanumeric only, so they are safe to substitute with sed).
set -eu

render() {
    sed \
        -e "s/__API_DB_PASSWORD__/${API_DB_PASSWORD}/g" \
        -e "s/__BACKOFFICE_DB_PASSWORD__/${BACKOFFICE_DB_PASSWORD}/g" \
        -e "s/__INGEST_DB_PASSWORD__/${INGEST_DB_PASSWORD}/g" \
        -e "s/__DBT_DB_PASSWORD__/${DBT_DB_PASSWORD}/g" \
        -e "s/__METABASE_DB_PASSWORD__/${METABASE_DB_PASSWORD}/g" \
        -e "s/__AIRFLOW_DB_PASSWORD__/${AIRFLOW_DB_PASSWORD}/g" \
        "$1"
}

PSQL="psql -v ON_ERROR_STOP=1 --username ${POSTGRES_USER} --no-psqlrc --quiet"

render /bootstrap/roles.sql | $PSQL --dbname postgres

$PSQL --dbname postgres <<'EOSQL'
SELECT 'CREATE DATABASE holidayops OWNER api_owner'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'holidayops')\gexec
SELECT 'CREATE DATABASE airflow OWNER airflow'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'airflow')\gexec
SELECT 'CREATE DATABASE metabase OWNER metabase'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'metabase')\gexec
EOSQL

$PSQL --dbname holidayops -f /bootstrap/database.sql
echo "holidayops bootstrap: roles, databases and schemas ready"
