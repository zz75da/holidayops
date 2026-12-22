"""Shared pytest fixtures (API tests and Django tests use the same test database)."""

import os
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from holidayops_core.auth.tokens import TokenConfig, generate_rsa_keypair, issue_user_token
from holidayops_core.domain.enums import Role
from tests.support import testdb


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Every test that needs the database is an integration test (-m "not integration")."""
    for item in items:
        if "test_database" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def test_database() -> testdb.TestDatabase:
    """Create, migrate and seed the throwaway database once per test session."""
    if not testdb.is_available():
        if os.environ.get("HOLIDAYOPS_REQUIRE_DB") == "1":
            pytest.fail("Test PostgreSQL is required but unreachable.")
        pytest.skip("Test PostgreSQL not running: start it with .\\tasks.ps1 test-db")
    from holidayops_api.seed import seed_demo, seed_reference

    db = testdb.create()
    engine = create_engine(db.api_url)
    with Session(engine) as session:
        seed_reference(session)
        seed_demo(session, date.today())
        session.commit()
    engine.dispose()
    return db


@pytest.fixture(scope="session")
def api_engine(test_database: testdb.TestDatabase) -> Iterator[Engine]:
    engine = create_engine(test_database.api_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def jwt_keys() -> tuple[bytes, bytes]:
    return generate_rsa_keypair(key_size=2048)


@pytest.fixture(scope="session")
def jwt_public_key_file(
    jwt_keys: tuple[bytes, bytes], tmp_path_factory: pytest.TempPathFactory
) -> Path:
    path = tmp_path_factory.mktemp("keys") / "jwt_public.pem"
    path.write_bytes(jwt_keys[1])
    return path


@pytest.fixture(scope="session")
def jwt_private_key_file(
    jwt_keys: tuple[bytes, bytes], tmp_path_factory: pytest.TempPathFactory
) -> Path:
    path = tmp_path_factory.mktemp("keys") / "jwt_private.pem"
    path.write_bytes(jwt_keys[0])
    return path


TokenFactory = Callable[..., dict[str, str]]


@pytest.fixture(scope="session")
def auth_headers(jwt_keys: tuple[bytes, bytes]) -> TokenFactory:
    """auth_headers(Role.FNB, ["KOP"]) -> {"Authorization": "Bearer ..."}"""

    def make(
        role: Role, camps: list[str] | None = None, subject: str | None = None
    ) -> dict[str, str]:
        token = issue_user_token(
            private_key_pem=jwt_keys[0],
            config=TokenConfig(),
            subject=subject or f"test.{role.value}",
            role=role,
            camps=camps or [],
        )
        return {"Authorization": f"Bearer {token}"}

    return make
