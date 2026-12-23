"""Throwaway test database, bootstrapped exactly like the real one.

Uses the same infra/postgres/bootstrap SQL as the container init script, then the
Alembic migrations, so tests exercise the real roles and grants.
Server: `tasks test-db` locally (tmpfs container on port 55432), a service container in CI.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = ROOT / "infra" / "postgres" / "bootstrap"
ALEMBIC_INI = ROOT / "services" / "api" / "alembic.ini"

ADMIN_URL = os.environ.get(
    "HOLIDAYOPS_TEST_ADMIN_URL",
    "postgresql://postgres:test-only-postgres@127.0.0.1:55432/postgres",
)
TEST_DB = "holidayops_test"
ROLE_PASSWORD = "test-only-pw"  # throwaway server; allow-listed in .gitleaks.toml
PLACEHOLDERS = (
    "API_DB_PASSWORD",
    "BACKOFFICE_DB_PASSWORD",
    "INGEST_DB_PASSWORD",
    "DBT_DB_PASSWORD",
    "METABASE_DB_PASSWORD",
    "AIRFLOW_DB_PASSWORD",
)


@dataclass(frozen=True)
class TestDatabase:
    __test__ = False  # not a pytest test class

    admin_url: str
    api_url: str  # SQLAlchemy URL as api_owner
    backoffice_conninfo: str  # libpq conninfo as backoffice_app
    host: str
    port: int


def is_available(admin_url: str = ADMIN_URL) -> bool:
    try:
        with psycopg.connect(admin_url, connect_timeout=2):
            return True
    except psycopg.OperationalError:
        return False


def _render(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for name in PLACEHOLDERS:
        text = text.replace(f"__{name}__", ROLE_PASSWORD)
    return text


def create(admin_url: str = ADMIN_URL, name: str = TEST_DB, revision: str = "head") -> TestDatabase:
    """Drop and recreate a test database, then migrate it (to head by default)."""
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(_render(BOOTSTRAP / "roles.sql").encode())
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        conn.execute(sql.SQL("CREATE DATABASE {} OWNER api_owner").format(sql.Identifier(name)))
    with psycopg.connect(make_conninfo(admin_url, dbname=name), autocommit=True) as conn:
        conn.execute(_render(BOOTSTRAP / "database.sql").encode())

    params = conninfo_to_dict(admin_url)
    host, port = str(params.get("host", "127.0.0.1")), int(params.get("port", 5432))
    api_url = f"postgresql+psycopg://api_owner:{ROLE_PASSWORD}@{host}:{port}/{name}"
    migrate(api_url, revision)
    return TestDatabase(
        admin_url=admin_url,
        api_url=api_url,
        backoffice_conninfo=make_conninfo(
            host=host, port=port, dbname=name, user="backoffice_app", password=ROLE_PASSWORD
        ),
        host=host,
        port=port,
    )


def alembic_config(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def migrate(url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def drop(name: str, admin_url: str = ADMIN_URL) -> None:
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
