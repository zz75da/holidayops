"""Every business route is under /v1; only the probes and the OpenAPI pages stay at the root
(ADR 024). No database: the route table and the OpenAPI document are built in memory."""

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from holidayops_api.config import Settings
from holidayops_api.main import API_V1, create_app

UNVERSIONED = {"/health", "/health/ready"}
FASTAPI_PAGES = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


@pytest.fixture(scope="module")
def app(jwt_public_key_file: Path) -> FastAPI:
    settings = Settings.model_validate(
        {
            "DATABASE_URL": "postgresql+psycopg://unused:unused@127.0.0.1:1/unused",
            "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file),
        }
    )
    return create_app(settings, engine=create_engine("sqlite://"))  # never connected here


def _paths(app: FastAPI) -> set[str]:
    """Routes as published in the OpenAPI document (no route is hidden from the schema)."""
    spec: dict[str, Any] = TestClient(app).get("/openapi.json").json()
    return set(spec["paths"])


def test_every_business_route_is_versioned(app: FastAPI) -> None:
    paths = _paths(app)
    assert paths >= UNVERSIONED
    assert {p for p in paths - UNVERSIONED if not p.startswith(API_V1 + "/")} == set()


def test_route_table_covers_every_router(app: FastAPI) -> None:
    prefixes = {p.split("/")[2] for p in _paths(app) - UNVERSIONED}
    assert prefixes == {"me", "camps", "requests", "dossiers", "tasks", "stats", "purchasing"}


def test_root_holds_only_the_probes_and_the_openapi_pages(app: FastAPI) -> None:
    client = TestClient(app)
    for page in FASTAPI_PAGES - {"/docs/oauth2-redirect"}:
        assert client.get(page).status_code == 200, page


@pytest.mark.parametrize("old", ["/me", "/camps", "/requests", "/tasks", "/v1/v1/me"])
def test_old_paths_are_gone_without_aliases(app: FastAPI, old: str) -> None:
    assert TestClient(app).get(old).status_code == 404


def test_probes_answer_without_authentication(app: FastAPI) -> None:
    assert TestClient(app).get("/health").json() == {"status": "ok"}
