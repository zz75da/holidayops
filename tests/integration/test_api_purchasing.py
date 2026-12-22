"""Purchasing: anonymous weekly diet counts and lead times (ADR 021), on the real API."""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_core.domain.enums import DietCode, Role
from tests.support.factories import Guest, stay
from tests.support.queries import audit_events

CAMP = "RIV"
MONDAY = date.fromisocalendar(2031, 10, 1)  # far from the seeded stays
WEEK = "2031-W10"
URL = "/v1/purchasing/diet-counts"


def _get(client: TestClient, headers: dict[str, str], **params: Any) -> Any:
    return client.get(URL, params={"camp_code": CAMP, "week": WEEK, **params}, headers=headers)


def _cells(response: Any) -> dict[tuple[str, str], dict[str, Any]]:
    assert response.status_code == 200, response.text
    return {(c["week"], c["diet_code"]): c for c in response.json()}


@pytest.mark.parametrize("role", list(Role))
def test_only_purchasing_reads_diet_counts(
    client: TestClient, auth_headers: TokenFactory, role: Role
) -> None:
    r = _get(client, auth_headers(role, [CAMP]))
    assert r.status_code == (200 if role is Role.PURCHASING else 403)


def test_counts_are_banded_below_three_and_carry_lead_times(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    stay(db, CAMP, MONDAY, MONDAY + timedelta(days=4), [Guest(DietCode.HALAL)] * 3)
    stay(db, CAMP, MONDAY, MONDAY + timedelta(days=2), [Guest(DietCode.KOSHER)])
    cells = _cells(_get(client, auth_headers(Role.PURCHASING)))
    halal, kosher = cells[(WEEK, "halal")], cells[(WEEK, "kosher")]
    assert (halal["guests"], halal["guest_nights"], halal["order_for_guests"]) == ("3", 12, 3)
    assert (kosher["guests"], kosher["guest_nights"], kosher["order_for_guests"]) == (
        "1-2",
        None,
        2,
    )
    assert (halal["lead_time_days"], halal["lead_time_is_assumption"]) == (14, True)
    assert (kosher["lead_time_days"], kosher["lead_time_is_assumption"]) == (21, True)
    forbidden = {"traveller", "name", "dossier", "reference", "label", "allergen_codes"}
    assert not forbidden & set(halal)


def test_differencing_cannot_isolate_one_guest(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    # Three halal guests all week, and one more who stays only Tuesday to Thursday morning:
    # an attacker wants to learn about that one guest by subtracting two answers.
    stay(db, CAMP, MONDAY, MONDAY + timedelta(days=7), [Guest(DietCode.HALAL)] * 3)
    stay(db, CAMP, MONDAY + timedelta(days=1), MONDAY + timedelta(days=3), [Guest(DietCode.HALAL)])
    headers = auth_headers(Role.PURCHASING)

    # 1. The ranges that would isolate the guest are refused, not silently widened.
    for params in (
        {"date_from": "2031-03-04", "date_to": "2031-03-06"},
        {"week": "2031-03-04"},  # a date, not an ISO week
        {"night": "2031-03-04"},
    ):
        assert _get(client, headers, **params).status_code == 422, params
    assert client.get(URL, params={"week": WEEK}, headers=headers).status_code == 422  # no camp

    # 2. Every legal question returns the same fixed cell for that week, so any difference
    #    between two answers is zero for it: whole cells only, never part of one.
    answers = [
        _get(client, headers),
        _get(client, headers, weeks=2),
        _get(client, headers, week="2031-W09", weeks=3),
    ]
    cells = [_cells(a)[(WEEK, "halal")] for a in answers]
    assert all(c == cells[0] for c in cells)
    assert (cells[0]["guests"], cells[0]["guest_nights"]) == ("4", 23)
    # The neighbouring weeks carry nothing that could be subtracted from it.
    assert ("2031-W09", "halal") not in _cells(answers[2])
    assert ("2031-W11", "halal") not in _cells(answers[2])


def test_every_call_is_audited_with_counts_only(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    before = len(audit_events(db, "diet_count.view"))
    _get(client, auth_headers(Role.PURCHASING, subject="purchasing"))
    events = audit_events(db, "diet_count.view")
    assert len(events) == before + 1
    event = events[-1]
    assert (event.actor, event.camp_code, event.outcome) == ("purchasing", CAMP, "granted")
    assert set(event.payload) == {"week", "weeks", "cells"}


def test_lead_times_are_reference_data_edited_by_purchasing(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    headers = auth_headers(Role.PURCHASING, subject="purchasing")
    listed = client.get("/v1/purchasing/lead-times", headers=headers).json()
    defaults = {(r["camp_code"], r["diet_code"]): r for r in listed}
    assert defaults[(None, "halal")]["is_assumption"] is True

    body = {"camp_code": CAMP, "diet_code": "halal", "lead_days": 10, "note": "supplier X"}
    r = client.put("/v1/purchasing/lead-times", json=body, headers=headers)
    assert r.status_code == 200, r.text
    assert (r.json()["is_assumption"], r.json()["updated_by"]) == (False, "purchasing")
    assert audit_events(db, "lead_time.edit")

    stay(db, CAMP, MONDAY, MONDAY + timedelta(days=2), [Guest(DietCode.HALAL)] * 3)
    cell = _cells(_get(client, headers))[(WEEK, "halal")]
    assert (cell["lead_time_days"], cell["lead_time_is_assumption"]) == (10, False)

    other = auth_headers(Role.CAMP_MANAGER, [CAMP])
    assert client.put("/v1/purchasing/lead-times", json=body, headers=other).status_code == 403
    bad = {**body, "lead_days": 0}
    assert client.put("/v1/purchasing/lead-times", json=bad, headers=headers).status_code == 422


def test_openapi_documents_the_typed_response_with_an_example(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    assert "/v1/purchasing/diet-counts" in spec["paths"]
    schema = spec["components"]["schemas"]["DietCountOut"]
    assert schema["examples"][1]["guests"] == "1-2"
