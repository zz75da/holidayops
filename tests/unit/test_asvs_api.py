"""OWASP ASVS 5.0 Level 1 checks for the API and the images (docs/readiness/asvs-l1.md).

No database: routing, CORS, content types and the OpenAPI document are checked on an app
whose engine is never connected (the same throwaway setup as ``openapi_doc.generate``).
"""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from holidayops_api import openapi_doc
from holidayops_api.config import Settings
from holidayops_api.main import create_app

ROOT = Path(__file__).resolve().parents[2]
SENSITIVE = re.compile(r"token|password|secret|api[_-]?key|session|email|allerg|health", re.I)


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    path = tmp_path_factory.mktemp("key") / "public.pem"
    path.write_bytes(
        key.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    settings = Settings.model_validate(
        {
            "DATABASE_URL": "postgresql+psycopg://asvs@localhost/none",
            "JWT_PUBLIC_KEY_PATH": str(path),
        }
    )
    app = create_app(settings)
    yield TestClient(app)
    app.state.engine.dispose()


def test_v3_4_2_no_cors_grant_to_a_foreign_origin(client: TestClient) -> None:
    for method in ("get", "options"):
        r = client.request(method, "/v1/me", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in r.headers
        assert "access-control-allow-credentials" not in r.headers


def test_v3_5_3_state_changing_operations_refuse_get(client: TestClient) -> None:
    some_id = "00000000-0000-0000-0000-000000000000"
    for path in (
        f"/v1/requests/{some_id}/validate",
        f"/v1/requests/{some_id}/reject",
        f"/v1/requests/{some_id}/correct",
        f"/v1/requests/{some_id}/findings/R015/clear",
    ):
        assert client.get(path).status_code == 405, path
    document = openapi_doc.generate()
    gets = [p for p, item in document["paths"].items() if "get" in item]
    assert not any(p.rsplit("/", 1)[-1] in {"validate", "reject", "correct", "clear"} for p in gets)


def test_v4_1_1_responses_declare_their_content_type(client: TestClient) -> None:
    for r in (
        client.get("/health"),
        client.get("/v1/me"),  # 401
        client.get("/v1/nothing-here"),  # 404
        client.post("/v1/requests", content=b"not json", headers={"Authorization": "Bearer x"}),
    ):
        assert r.headers["content-type"].startswith("application/json"), r.status_code


def test_v14_2_1_no_sensitive_data_in_query_strings() -> None:
    document = openapi_doc.generate()
    query = [
        p["name"]
        for item in document["paths"].values()
        for op in item.values()
        if isinstance(op, dict)
        for p in op.get("parameters", [])
        if p.get("in") == "query"
    ]
    assert query, "expected some query parameters (filters, dates)"
    assert not [name for name in query if SENSITIVE.search(name)]


def test_v13_4_1_images_never_receive_source_control_or_secrets() -> None:
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    for entry in (".git", ".env", "secrets"):
        assert entry in ignored
    for dockerfile in ROOT.glob("services/*/Dockerfile"):
        text = dockerfile.read_text(encoding="utf-8")
        assert not re.search(r"^\s*COPY\s+\.\s", text, re.M), (
            f"{dockerfile} copies the whole context"
        )
