"""The responsibility rules are enforced by PostgreSQL itself, not only by convention."""

import psycopg
import pytest
from psycopg import errors
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.support.testdb import TestDatabase

HIDDEN_FROM_BACKOFFICE = (
    "ops.traveller_health",  # incl. allergen codes and diet codes (migration 0003)
    "ops.request_health",
    "ops.service_task_health",  # F&B notes: allergen codes, flags, diet rules
    "ops.dietary_aggregate",
    "ops.diet_lead_time",
    "ops.inbound_email",
    "ops.service_account",
    "audit.event",
)
READABLE_BY_BACKOFFICE = ("ops.camp", "ops.request", "ops.dossier", "ops.service_task")


@pytest.mark.parametrize("table", HIDDEN_FROM_BACKOFFICE)
def test_backoffice_role_cannot_read_sensitive_tables(
    test_database: TestDatabase, table: str
) -> None:
    with psycopg.connect(test_database.backoffice_conninfo) as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"SELECT 1 FROM {table} LIMIT 1")  # type: ignore[arg-type]


@pytest.mark.parametrize("table", READABLE_BY_BACKOFFICE)
def test_backoffice_role_reads_but_never_writes_business_tables(
    test_database: TestDatabase, table: str
) -> None:
    with psycopg.connect(test_database.backoffice_conninfo) as conn:
        conn.execute(f"SELECT count(*) FROM {table}")  # type: ignore[arg-type]
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"DELETE FROM {table}")  # type: ignore[arg-type]


def test_backoffice_role_cannot_create_in_ops(test_database: TestDatabase) -> None:
    with psycopg.connect(test_database.backoffice_conninfo) as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("CREATE TABLE ops.sneaky (id int)")


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit.event SET outcome = 'x'", "DELETE FROM audit.event", "TRUNCATE audit.event"],
)
def test_audit_log_is_append_only(db: Session, statement: str) -> None:
    db.execute(
        text(
            "INSERT INTO audit.event (actor, actor_kind, action, entity_type, outcome, "
            "payload) VALUES ('t', 'user', 'test', 'x', 'granted', '{}')"
        )
    )
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(statement))


def test_backoffice_role_cannot_read_health_or_diet_columns(test_database: TestDatabase) -> None:
    # Column-level check too, so a later table-level grant could not expose them silently.
    with psycopg.connect(test_database.backoffice_conninfo) as conn:
        for column in ("diet_code", "allergen_codes", "anaphylaxis_risk", "label"):
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(f"SELECT {column} FROM ops.traveller_health LIMIT 1")  # type: ignore[arg-type]
            conn.rollback()
