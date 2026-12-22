"""Migrations on a real PostgreSQL: models match them, and every step goes down and up again.

Runs on its own database (never the session's test database) so it can move between
revisions freely.
"""

from collections.abc import Iterator

import psycopg
import pytest
from alembic import command

from tests.support import testdb

NAME = "holidayops_migrations"


@pytest.fixture
def migration_db(test_database: testdb.TestDatabase) -> Iterator[testdb.TestDatabase]:
    db = testdb.create(test_database.admin_url, name=NAME)
    yield db
    testdb.drop(NAME, test_database.admin_url)


def _conn(db: testdb.TestDatabase) -> psycopg.Connection:
    return psycopg.connect(db.api_url.replace("postgresql+psycopg://", "postgresql://"))


def test_models_match_migrations_and_the_chain_round_trips(
    migration_db: testdb.TestDatabase,
) -> None:
    cfg = testdb.alembic_config(migration_db.api_url)
    command.check(cfg)  # raises if the models and the migrations differ
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    command.check(cfg)


def test_0002_downgrade_releases_held_tasks(migration_db: testdb.TestDatabase) -> None:
    cfg = testdb.alembic_config(migration_db.api_url)
    with _conn(migration_db) as conn:
        camp = conn.execute(
            "INSERT INTO ops.camp (code, name, region, status, notification_domain) "
            "VALUES ('TST', 'Test camp', 'Test', 'open', 'tst.example.test') RETURNING id"
        ).fetchone()
        assert camp is not None
        conn.execute(
            "INSERT INTO ops.service_task (camp_id, department, title, priority, status, "
            "contains_health_ref) VALUES (%s, 'fnb', 't', 'critical', "
            "'pending_guest_confirmation', true)",
            (camp[0],),
        )
    command.downgrade(cfg, "0001")
    with _conn(migration_db) as conn:
        assert conn.execute("SELECT status FROM ops.service_task").fetchall() == [("todo",)]
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("UPDATE ops.service_task SET status = 'pending_guest_confirmation'")
    command.upgrade(cfg, "head")
    with _conn(migration_db) as conn:
        conn.execute("UPDATE ops.service_task SET status = 'pending_guest_confirmation'")


def test_0003_seeds_lead_times_as_assumptions_and_round_trips(
    migration_db: testdb.TestDatabase,
) -> None:
    cfg = testdb.alembic_config(migration_db.api_url)
    query = (
        "SELECT diet_code, lead_days, is_assumption FROM ops.diet_lead_time "
        "WHERE camp_id IS NULL ORDER BY diet_code"
    )
    with _conn(migration_db) as conn:
        assert conn.execute(query).fetchall() == [("halal", 14, True), ("kosher", 21, True)]
        with pytest.raises(psycopg.errors.UniqueViolation):  # one default per diet
            conn.execute(
                "INSERT INTO ops.diet_lead_time (camp_id, diet_code, lead_days, updated_by) "
                "VALUES (NULL, 'halal', 7, 't')"
            )
    command.downgrade(cfg, "0002")
    with _conn(migration_db) as conn:
        assert conn.execute("SELECT to_regclass('ops.diet_lead_time')").fetchone() == (None,)
        columns = conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'ops' AND table_name = 'traveller_health'"
        ).fetchall()
        assert ("diet_code",) not in columns
    command.upgrade(cfg, "head")
    with _conn(migration_db) as conn:
        assert len(conn.execute(query).fetchall()) == 2
