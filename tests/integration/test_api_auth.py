"""Authentication: JWT users, API-key services, and what is refused."""

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.models import AuditEvent, ServiceAccount
from holidayops_core.domain.enums import Role


def test_health_endpoints_are_public(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_no_credentials_is_401(client: TestClient) -> None:
    r = client.get("/v1/me")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_garbage_tokens_are_401(client: TestClient) -> None:
    for header in ("Bearer", "Bearer abc.def.ghi", "Basic dXNlcjpwYXNz", "Token x"):
        assert client.get("/v1/me", headers={"Authorization": header}).status_code == 401


def test_me_reflects_token(client: TestClient, auth_headers: TokenFactory) -> None:
    r = client.get("/v1/me", headers=auth_headers(Role.FNB, ["KOP"], subject="fnb.kop"))
    assert r.status_code == 200
    assert r.json() == {
        "subject": "fnb.kop",
        "kind": "user",
        "role": "fnb",
        "camps": ["KOP"],
        "scopes": [],
    }


def test_service_key(client: TestClient, service_key: str) -> None:
    r = client.get("/v1/me", headers={"X-API-Key": service_key})
    assert r.status_code == 200
    assert r.json()["kind"] == "service"
    assert r.json()["scopes"] == ["request.create"]


def test_bad_or_inactive_service_key(client: TestClient, service_key: str, db: Session) -> None:
    prefix = service_key.split("_", 1)[1].split(".", maxsplit=1)[0]
    tampered = service_key[:-2] + ("aa" if not service_key.endswith("aa") else "bb")
    for key in (tampered, "sok_unknown.secret", "not-a-key", "sok_.x"):
        assert client.get("/v1/me", headers={"X-API-Key": key}).status_code == 401
    db.execute(
        update(ServiceAccount).where(ServiceAccount.key_prefix == prefix).values(active=False)
    )
    db.commit()
    assert client.get("/v1/me", headers={"X-API-Key": service_key}).status_code == 401


def test_service_key_cannot_read(client: TestClient, service_key: str, db: Session) -> None:
    r = client.get("/v1/requests", headers={"X-API-Key": service_key})
    assert r.status_code == 403
    denial = db.scalars(select(AuditEvent).where(AuditEvent.actor == "service:test-worker")).one()
    assert denial.outcome == "denied"
    assert denial.action == "request.view"


def test_camps_listing(client: TestClient, auth_headers: TokenFactory) -> None:
    r = client.get("/v1/camps", headers=auth_headers(Role.ADMIN))
    assert r.status_code == 200
    assert [c["code"] for c in r.json()] == ["BAO", "CRT", "KOP", "MIG", "RIV", "SWP"]
