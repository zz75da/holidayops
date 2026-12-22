"""Operator CLI: seed and service-account creation."""

import uuid

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from holidayops_api import cli
from holidayops_api.config import get_settings
from holidayops_api.models import ServiceAccount
from holidayops_api.security.api_keys import split_api_key, verify_secret
from tests.support.testdb import TestDatabase


@pytest.fixture
def cli_env(test_database: TestDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", test_database.api_url)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("cli_env")
def test_seed_is_idempotent(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["seed"]) == 0
    assert "already present" in capsys.readouterr().out


@pytest.mark.usefixtures("cli_env")
def test_create_service_account_prints_key_once(
    capsys: pytest.CaptureFixture[str], api_engine: Engine
) -> None:
    name = f"cli-{uuid.uuid4().hex[:8]}"
    assert cli.main(["create-service-account", "--name", name, "--scopes", "request.create"]) == 0
    key = capsys.readouterr().out.strip()
    parts = split_api_key(key)
    assert parts is not None
    with Session(api_engine) as session:
        account = session.scalars(select(ServiceAccount).where(ServiceAccount.name == name)).one()
        assert account.scopes == ["request.create"]
        assert parts[1] not in account.key_hash  # only the hash is stored
        assert verify_secret(parts[1], account.key_hash)
        session.delete(account)
        session.commit()
    assert (
        cli.main(["create-service-account", "--name", "cli-dup", "--scopes", "request.create"]) == 0
    )
    capsys.readouterr()
    assert (
        cli.main(["create-service-account", "--name", "cli-dup", "--scopes", "request.create"]) == 1
    )
    with Session(api_engine) as session:
        session.delete(
            session.scalars(select(ServiceAccount).where(ServiceAccount.name == "cli-dup")).one()
        )
        session.commit()


def test_unknown_scope_is_rejected() -> None:
    with pytest.raises(SystemExit):
        cli.main(["create-service-account", "--name", "x", "--scopes", "god.mode"])
