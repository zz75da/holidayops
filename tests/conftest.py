"""API test fixtures: each test runs in a transaction rolled back at the end."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker

from holidayops_api.config import Settings
from holidayops_api.main import create_app
from holidayops_api.models import ServiceAccount
from holidayops_api.security.api_keys import generate_api_key
from holidayops_core.permissions.actions import Action
from tests.support.testdb import TestDatabase

# The performance smoke is a deep gate (nightly / pre-merge), not part of the default run.
collect_ignore = [] if os.environ.get("HOLIDAYOPS_PERF") == "1" else ["perf"]


@pytest.fixture
def connection(api_engine: Engine) -> Iterator[Connection]:
    with api_engine.connect() as conn:
        outer = conn.begin()
        yield conn
        outer.rollback()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    """Session sharing the test transaction (sees what the API wrote, then rolls back)."""
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()


@pytest.fixture
def app(
    test_database: TestDatabase,
    api_engine: Engine,
    connection: Connection,
    jwt_public_key_file: Path,
) -> FastAPI:
    settings = Settings.model_validate(
        {"DATABASE_URL": test_database.api_url, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    application = create_app(settings, engine=api_engine)
    application.state.session_factory = sessionmaker(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def service_key(db: Session) -> str:
    """API key of a worker service account allowed to create requests."""
    key = generate_api_key()
    db.add(
        ServiceAccount(
            name="test-worker",
            key_prefix=key.prefix,
            key_hash=key.key_hash,
            scopes=[Action.REQUEST_CREATE.value],
        )
    )
    db.commit()
    return key.plaintext
