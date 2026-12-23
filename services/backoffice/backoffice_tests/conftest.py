"""Django test fixtures. The database is the shared one, already migrated by Alembic."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from holidayops_api.config import Settings
from holidayops_api.main import create_app
from holidayops_bo.accounts.models import User
from holidayops_bo.api_client import ApiClient
from holidayops_core.domain.enums import Role
from tests.support.testdb import TestDatabase

PASSWORD = "correct-horse-battery-staple"

# Browser tests (Playwright) run only when asked: `tasks.ps1 e2e` or the CI `e2e` job.
# Ignoring the folder (not its files) also keeps its conftest, which imports Playwright, unloaded.
collect_ignore = [] if os.environ.get("HOLIDAYOPS_E2E") == "1" else ["e2e"]


@pytest.fixture(scope="session")
def django_db_setup(test_database: TestDatabase, django_db_blocker: Any) -> None:
    """Use the Alembic-migrated test database; only apply Django's own migrations."""
    with django_db_blocker.unblock():
        call_command("migrate", verbosity=0)


@pytest.fixture(autouse=True)
def _jwt_key(settings: Any, jwt_private_key_file: Path) -> None:
    settings.JWT_PRIVATE_KEY_PATH = jwt_private_key_file


UserFactory = Callable[..., User]


@pytest.fixture
def make_user(db: None) -> UserFactory:
    def make(
        role: Role, camps: list[str] | None = None, username: str | None = None, **extra: Any
    ) -> User:
        user = User(
            username=username or f"{role.value}.{'-'.join(camps or ['all'])}",
            role=role.value,
            camps=camps or [],
            **extra,
        )
        user.set_password(PASSWORD)
        user.save()
        return user

    return make


@pytest.fixture
def api_app(test_database: TestDatabase, api_engine: Engine, jwt_public_key_file: Path) -> FastAPI:
    settings = Settings.model_validate(
        {"DATABASE_URL": test_database.api_url, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    return create_app(settings, engine=api_engine)


@pytest.fixture
def live_api(api_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Route the back-office's API calls to the real FastAPI app, in-process."""
    http = TestClient(api_app)

    def factory(user: User, http_client: Any = None) -> ApiClient:
        return ApiClient(user, http=http)

    monkeypatch.setattr("holidayops_bo.dashboard.views.ApiClient", factory)
    return http
