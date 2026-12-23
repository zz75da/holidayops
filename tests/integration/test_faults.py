"""Fault tests on PostgreSQL (ISO 25010 reliability; performance-budget.md "Faults").

- Connection lost (database restarted, idle connection killed): the API recovers by itself;
  a request either succeeds or gets a clean 503, never a 500.
- Malformed or oversized email bodies: a visible 4xx that says what is wrong, no stack trace.
"""

from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import TokenFactory
from holidayops_api.config import Settings
from holidayops_api.main import create_app
from holidayops_api.security.http import MAX_BODY_BYTES
from holidayops_core.domain.enums import Role
from tests.integration.test_api_requests import payload
from tests.support.testdb import TestDatabase

pytestmark = pytest.mark.integration

LEAKS = ("Traceback", 'File "', "psycopg", "sqlalchemy", "SELECT")


def test_api_recovers_after_its_database_connection_is_killed(
    test_database: TestDatabase, jwt_public_key_file: Path, auth_headers: TokenFactory
) -> None:
    settings = Settings.model_validate(
        {"DATABASE_URL": test_database.api_url, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    app = create_app(settings)  # its own engine and pool, as in production
    client = TestClient(app, raise_server_exceptions=False)
    headers = auth_headers(Role.RESERVATIONS)
    try:
        assert client.get("/v1/camps", headers=headers).status_code == 200
        with app.state.engine.connect() as conn:  # the pooled connection the API reuses
            pid = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
        with psycopg.connect(test_database.admin_url, autocommit=True) as admin:
            killed = admin.execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone()
        assert killed == (True,)
        codes = [client.get("/v1/camps", headers=headers).status_code for _ in range(3)]
        assert set(codes) <= {200, 503}, codes  # never a 500
        assert codes[-1] == 200, codes  # pre-ping replaced the dead connection
        assert client.get("/health/ready").status_code == 200
    finally:
        app.state.engine.dispose()


def test_malformed_and_oversized_emails_get_a_visible_error(
    client: TestClient, service_key: str
) -> None:
    worker = {"X-API-Key": service_key}
    cases = []
    broken_json = client.post(
        "/v1/requests",
        content=b'{"email": {"message_id": ',
        headers={**worker, "Content-Type": "application/json"},
    )
    cases.append(("broken JSON", broken_json, 422))
    no_body = payload()
    del no_body["email"]["body_text"]
    cases.append(("missing body", client.post("/v1/requests", json=no_body, headers=worker), 422))
    bad_date = payload()
    bad_date["email"]["received_at"] = "yesterday"
    cases.append(("bad date", client.post("/v1/requests", json=bad_date, headers=worker), 422))
    huge = payload()
    huge["email"]["body_text"] = "x" * (MAX_BODY_BYTES + 1)
    cases.append(("oversized", client.post("/v1/requests", json=huge, headers=worker), 413))
    for name, r, expected in cases:
        assert r.status_code == expected, (name, r.status_code, r.text[:300])
        assert r.json()["detail"], name  # says what is wrong
        assert not any(leak in r.text for leak in LEAKS), (name, r.text[:300])
    missing = cases[1][1].json()["detail"]
    assert any("body_text" in str(err.get("loc")) for err in missing)
