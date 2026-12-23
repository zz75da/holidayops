"""Requests: created by the worker, always reviewed by a human, health data isolated."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.models import Request, RequestHealth
from holidayops_core.domain.enums import Role
from tests.support.queries import audit_events


def payload(message_id: str = "<new-1@example.org>", camp: str | None = "KOP") -> dict[str, Any]:
    return {
        "email": {
            "message_id": message_id,
            "from_address": "guest@example.org",
            "subject": "Holiday in July",
            "body_text": "We are 2 adults. My husband has a severe shellfish allergy.",
            "language": "en",
            "received_at": datetime.now(UTC).isoformat(),
        },
        "camp_code": camp,
        "category": "new_booking",
        "extraction": {
            "adults": {"value": 2, "quote": "2 adults", "confidence": 0.97},
            "health": [
                {
                    "kind": "allergy",
                    "label": "shellfish",
                    "severity": "severe",
                    "quote": "severe shellfish allergy",
                    "confidence": 0.9,
                }
            ],
        },
        "min_confidence": "0.9",
        "model": "test-model",
        "latency_ms": 1200,
    }


def test_worker_creates_request_needing_review(
    client: TestClient, service_key: str, db: Session
) -> None:
    r = client.post("/v1/requests", json=payload(), headers={"X-API-Key": service_key})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "needs_review"  # never auto-validated
    assert "health" not in body["extraction"]  # split out of the readable JSON
    assert body["health_view"] == "none"  # the worker cannot read health back
    assert body["body_text"] is None

    stored = db.get(Request, body["id"])
    assert stored is not None and "health" not in stored.extraction
    health = db.get(RequestHealth, stored.id)
    assert health is not None and health.items[0]["label"] == "shellfish"


def test_items_set_aside_by_the_filter_are_health_data_too(
    client: TestClient, service_key: str, db: Session
) -> None:
    # The extractor's payload also carries "discarded_health" (items the health filter set
    # aside, possibly real needs): never in the extraction JSON the back-office can read.
    body = payload("<discarded-1@example.org>")
    body["extraction"]["discarded_health"] = [
        {"kind": "allergy", "label": "nuts", "quote": "no nuts", "reason": "quote_not_found"}
    ]
    r = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key})
    assert r.status_code == 201, r.text
    stored = db.get(Request, r.json()["id"])
    assert stored is not None and "discarded_health" not in stored.extraction
    health = db.get(RequestHealth, stored.id)
    assert health is not None
    assert [i.get("reason") for i in health.items] == [None, "quote_not_found"]


def test_duplicate_email_is_409(client: TestClient, service_key: str) -> None:
    headers = {"X-API-Key": service_key}
    assert client.post("/v1/requests", json=payload(), headers=headers).status_code == 201
    assert client.post("/v1/requests", json=payload(), headers=headers).status_code == 409


def test_unknown_camp_is_422(client: TestClient, service_key: str) -> None:
    r = client.post("/v1/requests", json=payload(camp="XXX"), headers={"X-API-Key": service_key})
    assert r.status_code == 422


@pytest.mark.parametrize(
    ("role", "camps", "sees_body", "health_view"),
    [
        (Role.RESERVATIONS, [], True, "full"),
        (Role.CAMP_MANAGER, ["KOP"], True, "full"),
        (Role.FNB, ["KOP"], False, "flag"),
        (Role.HOUSEKEEPING, ["KOP"], False, "flag"),
        (Role.GUEST_RELATIONS, [], False, "none"),
    ],
)
def test_health_and_body_visibility(
    client: TestClient,
    service_key: str,
    db: Session,
    auth_headers: TokenFactory,
    role: Role,
    camps: list[str],
    sees_body: bool,
    health_view: str,
) -> None:
    created = client.post("/v1/requests", json=payload(), headers={"X-API-Key": service_key}).json()
    r = client.get(f"/v1/requests/{created['id']}", headers=auth_headers(role, camps))
    assert r.status_code == 200
    body = r.json()
    assert body["health_view"] == health_view
    assert (body["body_text"] is not None) is sees_body
    if health_view == "full":
        assert body["health"][0]["label"] == "shellfish"
        assert body["dietary_check_required"] is True
    elif health_view == "flag":
        assert body["health"] is None
        assert body["dietary_check_required"] is True
    else:
        assert body["health"] is None and body["dietary_check_required"] is None
    reads = [e for e in audit_events(db, "health.view") if e.entity_id == created["id"]]
    assert len(reads) == (0 if health_view == "none" else 1)
    assert all("shellfish" not in str(e.payload) for e in reads)  # no details in the log


def test_list_is_scoped_by_camp(
    client: TestClient, service_key: str, auth_headers: TokenFactory
) -> None:
    client.post("/v1/requests", json=payload("<a@x>", "CRT"), headers={"X-API-Key": service_key})
    client.post("/v1/requests", json=payload("<b@x>", None), headers={"X-API-Key": service_key})
    kop = client.get("/v1/requests", headers=auth_headers(Role.FNB, ["KOP"])).json()
    assert {r["camp_code"] for r in kop} == {"KOP"}  # no CRT, no unassigned
    everything = client.get("/v1/requests", headers=auth_headers(Role.RESERVATIONS)).json()
    assert {"KOP", "CRT", None} <= {r["camp_code"] for r in everything}


def test_validate_then_cannot_validate_twice(
    client: TestClient, service_key: str, db: Session, auth_headers: TokenFactory
) -> None:
    created = client.post("/v1/requests", json=payload(), headers={"X-API-Key": service_key}).json()
    headers = auth_headers(Role.RESERVATIONS, subject="resa")
    r = client.post(f"/v1/requests/{created['id']}/validate", json={"note": "ok"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["status"] == "validated"
    assert r.json()["reviewed_by"] == "resa"
    again = client.post(f"/v1/requests/{created['id']}/reject", json={}, headers=headers)
    assert again.status_code == 409
    events = [e for e in audit_events(db, "request.validated") if e.entity_id == created["id"]]
    assert len(events) == 1 and events[0].actor == "resa"


def test_status_filter(client: TestClient, auth_headers: TokenFactory, db: Session) -> None:
    r = client.get(
        "/v1/requests", params={"status": "needs_review"}, headers=auth_headers(Role.RESERVATIONS)
    )
    assert r.status_code == 200
    ids = {row["id"] for row in r.json()}
    expected = {
        str(i) for i in db.scalars(select(Request.id).where(Request.status == "needs_review"))
    }
    assert ids == expected


def test_unknown_request_is_404(client: TestClient, auth_headers: TokenFactory) -> None:
    r = client.get(
        "/v1/requests/00000000-0000-0000-0000-000000000000", headers=auth_headers(Role.RESERVATIONS)
    )
    assert r.status_code == 404


def test_oversized_email_body_is_refused(client: TestClient, service_key: str) -> None:
    body = payload()
    body["email"]["body_text"] = "x" * 100_001
    r = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key})
    assert r.status_code == 422  # schema cap
    huge = "x" * (1024 * 1024 + 1)
    r = client.post(
        "/v1/requests",
        content=huge,
        headers={"X-API-Key": service_key, "content-type": "application/json"},
    )
    assert r.status_code == 413  # size limit, before any parsing
    assert r.headers["cache-control"] == "no-store"


def _with_r015(message_id: str) -> dict[str, Any]:
    body = payload(message_id)
    body["extraction"]["fields"] = {
        "category": {"value": "new_booking", "quote": "Holiday in July", "confidence": 1.0},
        "adults": {
            "value": 2,
            "quote": "2 adults",
            "confidence": 0.0,
            "issues": ["tainted_by_injection"],
        },
    }
    body["extraction"]["findings"] = [
        {
            "code": "R015",
            "level": "blocker",
            "message": "instructions aimed at an AI",
            "field": None,
            "clear_requires_reason": True,
        },
        {
            "code": "R007",
            "level": "warning",
            "message": "check dates",
            "field": "check_in",
            "clear_requires_reason": False,
        },
    ]
    return body


def test_r015_blocks_validation_until_cleared_with_a_written_reason(
    client: TestClient, service_key: str, db: Session, auth_headers: TokenFactory
) -> None:
    created = client.post(
        "/v1/requests", json=_with_r015("<r015-1@x>"), headers={"X-API-Key": service_key}
    ).json()
    rid = created["id"]
    headers = auth_headers(Role.RESERVATIONS, subject="resa")
    blocked = client.post(f"/v1/requests/{rid}/validate", json={}, headers=headers)
    assert blocked.status_code == 409 and "R015" in blocked.json()["detail"]
    short = client.post(
        f"/v1/requests/{rid}/findings/R015/clear", json={"reason": "ok"}, headers=headers
    )
    assert short.status_code == 422
    warning = client.post(
        f"/v1/requests/{rid}/findings/R007/clear", json={"reason": "x" * 20}, headers=headers
    )
    assert warning.status_code == 404  # only blockers are cleared
    reason = "Checked with the guest by phone: the note is a forwarded signature."
    cleared = client.post(
        f"/v1/requests/{rid}/findings/R015/clear", json={"reason": reason}, headers=headers
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["extraction"]["clearances"]["R015"]["reason"] == reason
    assert cleared.json()["extraction"]["clearances"]["R015"]["by"] == "resa"
    ok = client.post(f"/v1/requests/{rid}/validate", json={}, headers=headers)
    assert ok.status_code == 200 and ok.json()["status"] == "validated"
    events = [e for e in audit_events(db, "request.finding_cleared") if e.entity_id == rid]
    assert len(events) == 1 and events[0].payload == {"code": "R015"}


def test_reject_needs_no_clearance(
    client: TestClient, service_key: str, auth_headers: TokenFactory
) -> None:
    rid = client.post(
        "/v1/requests", json=_with_r015("<r015-2@x>"), headers={"X-API-Key": service_key}
    ).json()["id"]
    r = client.post(
        f"/v1/requests/{rid}/reject", json={"note": "spam"}, headers=auth_headers(Role.RESERVATIONS)
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected"


def test_correct_records_the_previous_value_and_validates(
    client: TestClient, service_key: str, db: Session, auth_headers: TokenFactory
) -> None:
    body = payload("<correct-1@x>")
    body["extraction"]["fields"] = {"adults": {"value": 2, "quote": "2 adults"}}
    rid = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key}).json()["id"]
    headers = auth_headers(Role.RESERVATIONS, subject="resa")
    bad = client.post(
        f"/v1/requests/{rid}/correct", json={"fields": {"nope": 1}, "note": "fix"}, headers=headers
    )
    assert bad.status_code == 422
    no_note = client.post(
        f"/v1/requests/{rid}/correct", json={"fields": {"adults": 3}}, headers=headers
    )
    assert no_note.status_code == 422
    r = client.post(
        f"/v1/requests/{rid}/correct",
        json={
            "fields": {"adults": 3, "category": "modification", "camp_code": "CRT"},
            "note": "guest wrote three adults",
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "validated" and out["category"] == "modification"
    assert out["camp_code"] == "CRT"
    assert out["extraction"]["corrections"]["adults"]["from"] == 2
    assert out["extraction"]["corrections"]["adults"]["to"] == 3
    assert out["extraction"]["fields"]["adults"]["value"] == 2  # the model's value is kept
    events = [e for e in audit_events(db, "request.corrected") if e.entity_id == rid]
    assert events[0].payload == {"fields": ["adults", "camp_code", "category"]}


def test_correct_to_a_camp_outside_scope_is_denied(
    client: TestClient, service_key: str, auth_headers: TokenFactory
) -> None:
    rid = client.post(
        "/v1/requests", json=payload("<correct-2@x>"), headers={"X-API-Key": service_key}
    ).json()["id"]
    r = client.post(
        f"/v1/requests/{rid}/correct",
        json={"fields": {"camp_code": "CRT"}, "note": "moved"},
        headers=auth_headers(Role.CAMP_MANAGER, ["KOP"]),
    )
    assert r.status_code == 403


def test_validation_needs_a_category_when_the_model_gave_none(
    client: TestClient, service_key: str, db: Session, auth_headers: TokenFactory
) -> None:
    body = payload("<no-category-1@x>")
    body["extraction"]["fields"] = {"category": {"value": None, "quote": None}}
    rid = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key}).json()["id"]
    headers = auth_headers(Role.RESERVATIONS, subject="resa")
    listed = client.get("/v1/requests", headers=headers).json()
    assert next(r for r in listed if r["id"] == rid)["category_missing"] is True
    r = client.post(f"/v1/requests/{rid}/validate", json={"note": None}, headers=headers)
    assert r.status_code == 409 and "choose one before validating" in r.json()["detail"]
    bad = client.post(f"/v1/requests/{rid}/validate", json={"category": "holiday"}, headers=headers)
    assert bad.status_code == 422
    r = client.post(
        f"/v1/requests/{rid}/validate", json={"category": "billing_question"}, headers=headers
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "validated" and out["category"] == "billing_question"
    assert out["category_missing"] is False
    fix = out["extraction"]["corrections"]["category"]
    assert (fix["from"], fix["to"], fix["by"]) == (None, "billing_question", "resa")
    events = [e for e in audit_events(db, "request.corrected") if e.entity_id == rid]
    assert events[0].payload == {"fields": ["category"]}


def test_validating_with_the_suggested_category_records_no_correction(
    client: TestClient, service_key: str, auth_headers: TokenFactory
) -> None:
    body = payload("<category-kept-1@x>")
    body["extraction"]["fields"] = {"category": {"value": "new_booking", "quote": "Holiday"}}
    rid = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key}).json()["id"]
    r = client.post(
        f"/v1/requests/{rid}/validate",
        json={"category": "new_booking"},
        headers=auth_headers(Role.RESERVATIONS),
    )
    assert r.status_code == 200, r.text
    assert "corrections" not in r.json()["extraction"]


def test_demo_requests_load_once(db: Session) -> None:
    from holidayops_api.demo import demo_bodies, load_demo_requests

    first = load_demo_requests(db)
    again = load_demo_requests(db)
    assert (first.created, first.skipped) == (len(demo_bodies()), 0)
    assert (again.created, again.skipped) == (0, len(demo_bodies()))
    stored = db.scalars(select(Request)).all()
    assert all("health" not in r.extraction for r in stored)  # health split out


def test_health_finding_messages_are_hidden_without_the_full_health_view(
    client: TestClient, service_key: str, auth_headers: TokenFactory
) -> None:
    body = payload("<health-finding-1@x>")
    body["extraction"]["findings"] = [
        {"code": "R017", "level": "info", "message": "severe dietary need", "field": "health[0]"},
        {"code": "R003", "level": "warning", "message": "check_in missing", "field": "check_in"},
    ]
    rid = client.post("/v1/requests", json=body, headers={"X-API-Key": service_key}).json()["id"]
    flag = client.get(f"/v1/requests/{rid}", headers=auth_headers(Role.FNB, camps=["KOP"])).json()
    assert flag["health_view"] == "flag"
    messages = {f["code"]: f["message"] for f in flag["extraction"]["findings"]}
    assert "severe" not in messages["R017"] and messages["R003"] == "check_in missing"
    full = client.get(f"/v1/requests/{rid}", headers=auth_headers(Role.RESERVATIONS)).json()
    assert full["extraction"]["findings"][0]["message"] == "severe dietary need"
