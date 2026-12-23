"""Fault tests without a database (ISO 25010 reliability; performance-budget.md "Faults").

- PostgreSQL unreachable: business routes and the readiness probe answer 503 with
  ``Retry-After`` and a short message, never a stack trace or a driver message.
- Ollama unreachable: the extraction fails visibly (``ok`` false, the reason kept), with no
  invented field or health item; the request still goes to a human (every request is created
  in ``needs_review``). There is no ingestion worker yet, hence no queue or automatic retry to
  test: recorded as an open risk (docs/readiness/open-risks.toml).
"""

from datetime import date
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from conftest import TokenFactory
from holidayops_api.config import Settings
from holidayops_api.main import create_app
from holidayops_api.security.api_keys import generate_api_key
from holidayops_core.domain.enums import Role
from holidayops_core.evaluation import bench
from holidayops_core.extraction.extractor import EmailText, Extractor
from holidayops_core.extraction.llm import OllamaClient, OllamaOptions
from holidayops_core.extraction.payload import request_payload
from holidayops_core.rules.engine import evaluate

# Nothing listens on the discard port: connections are refused at once.
DEAD_DB = "postgresql+psycopg://api_owner:unused@127.0.0.1:9/none?connect_timeout=2"
LEAKS = ("Traceback", 'File "', "psycopg", "sqlalchemy", "OperationalError", "SELECT")


def _assert_unavailable(r: httpx.Response) -> None:
    assert r.status_code == 503, r.text
    assert r.headers["Retry-After"] == "5"
    assert r.json() == {"detail": "database unavailable, retry shortly"}
    assert not any(leak in r.text for leak in LEAKS), r.text


def test_database_down_gives_503_without_internals(
    jwt_public_key_file: Path, auth_headers: TokenFactory
) -> None:
    settings = Settings.model_validate(
        {"DATABASE_URL": DEAD_DB, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    client = TestClient(create_app(settings), raise_server_exceptions=False)
    headers = auth_headers(Role.RESERVATIONS)
    for path in ("/v1/camps", "/v1/requests", "/v1/dossiers"):
        _assert_unavailable(client.get(path, headers=headers))
    # A well-formed API key is checked against the database: unavailable, not "invalid key".
    key = generate_api_key().plaintext
    _assert_unavailable(client.get("/v1/me", headers={"X-API-Key": key}))
    ready = client.get("/health/ready")
    assert ready.status_code == 503
    assert not any(leak in ready.text for leak in LEAKS)
    assert client.get("/health").status_code == 200  # liveness does not need the database


def test_ollama_down_fails_visibly_and_invents_nothing() -> None:
    client = OllamaClient(
        "qwen3:4b-instruct-2507-q4_K_M",
        base_url="http://127.0.0.1:9",
        options=OllamaOptions(timeout_s=2),
    )
    email = EmailText(
        subject="Booking",
        body="We are 2 adults, one of us has a severe peanut allergy.",
        received_on=date(2027, 1, 10),
        language="en",
    )
    outcome = Extractor(client, bench.CAMP_REFS).run(email)
    result = outcome.result
    assert not result.ok
    assert result.error is not None and "cannot reach Ollama" in result.error
    assert not any(f.present for f in result.fields.values())
    assert result.health == []
    rules = evaluate(result, outcome.source, {}, email.received_on)
    payload = request_payload(result, rules)
    assert payload["ok"] is False
    assert "cannot reach Ollama" in payload["error"]
