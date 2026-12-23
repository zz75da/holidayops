"""API checks of the E2E suite: the /v1 endpoints behind the screens agree with the UI, never
return health data to a role without the full view, and logs carry no email or health text."""

import json
import logging
import re
import uuid
from typing import Any

import pytest
from django.test import Client
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.models import Request, RequestHealth
from holidayops_core.domain.enums import Role

from ..conftest import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)

ROLES: list[tuple[Role, list[str] | None]] = [
    (Role.RESERVATIONS, None),
    (Role.CAMP_MANAGER, ["KOP"]),
    (Role.FNB, ["KOP"]),
    (Role.HOUSEKEEPING, ["KOP"]),
    (Role.ACTIVITIES, ["KOP"]),
    (Role.GUEST_RELATIONS, None),
    (Role.FINANCE, None),
    (Role.PURCHASING, None),
    (Role.ADMIN, None),
]
HEALTH_KEYS = ("health", "discarded_health")


def _health_words(engine: Engine) -> re.Pattern[str]:
    """Every health quote and label stored for the demo requests (what must not leak)."""
    with Session(engine) as s:
        words = {
            str(item.get(k))
            for row in s.scalars(select(RequestHealth))
            for item in row.items
            for k in ("quote", "label")
            if item.get(k) and len(str(item.get(k))) > 3 and item.get(k) != "none"
        }
    return re.compile("|".join(re.escape(w) for w in sorted(words)), re.I)


def _status(http: TestClient, headers: dict[str, str], path: str) -> tuple[int, Any]:
    r = http.get(f"/v1{path}", headers=headers)
    return r.status_code, r.json() if r.headers.get("content-type", "").startswith(
        "application/json"
    ) else None


@pytest.mark.parametrize(("role", "camps"), ROLES)
def test_api_and_ui_agree_on_allow_and_deny(
    role: Role,
    camps: list[str] | None,
    demo: dict[str, uuid.UUID],
    api_http: TestClient,
    auth_headers: TokenFactory,
    make_user: UserFactory,
) -> None:
    headers = auth_headers(role, camps=camps or [])
    ui = Client()
    ui.force_login(make_user(role, camps, username=f"api-{role.value}-{uuid.uuid4().hex[:6]}"))
    list_api, _ = _status(api_http, headers, "/requests")
    list_ui = ui.get("/requests/").status_code
    assert (list_api == 200) == (list_ui == 200), (role, list_api, list_ui)
    for email_id, rid in demo.items():
        api, _ = _status(api_http, headers, f"/requests/{rid}")
        page = ui.get(f"/requests/{rid}/").status_code
        assert (api == 200) == (page == 200), (role, email_id, api, page)
        assert page != 500


@pytest.mark.parametrize(("role", "camps"), ROLES)
def test_no_health_data_without_the_full_view(
    role: Role,
    camps: list[str] | None,
    demo: dict[str, uuid.UUID],
    api_http: TestClient,
    auth_headers: TokenFactory,
    api_engine: Engine,
) -> None:
    headers = auth_headers(role, camps=camps or [])
    leaks = _health_words(api_engine)
    for email_id, rid in demo.items():
        status, body = _status(api_http, headers, f"/requests/{rid}")
        if status != 200:
            assert body is None or not leaks.search(json.dumps(body)), (role, email_id)
            continue
        assert not any(k in body["extraction"] for k in HEALTH_KEYS)  # never in the JSON
        if body["health_view"] == "full":
            continue
        assert body["health"] is None and body["body_text"] is None, (role, email_id)
        assert not leaks.search(json.dumps(body, ensure_ascii=False)), (role, email_id)
    status, rows = _status(api_http, headers, "/requests")
    if status == 200:
        assert not leaks.search(json.dumps(rows, ensure_ascii=False))


def test_logs_carry_no_email_body_or_health_text(
    demo: dict[str, uuid.UUID],
    make_user: UserFactory,
    api_engine: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    leaks = _health_words(api_engine)
    with Session(api_engine) as s:
        bodies = [r.email.body_text for r in s.scalars(select(Request)) if r.email]
    caplog.set_level(logging.DEBUG)
    ui = Client()
    ui.force_login(make_user(Role.RESERVATIONS, None, username=f"logs-{uuid.uuid4().hex[:6]}"))
    for rid in demo.values():
        assert ui.get(f"/requests/{rid}/").status_code == 200
    ui.post(f"/requests/{demo['fr-009']}/validate", {"note": "", "category": "new_booking"})
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert text  # the API client and the server did log something
    assert not leaks.search(text)
    for body in bodies:
        lines = [ln for ln in body.splitlines() if len(ln) > 20]
        assert not any(ln in text for ln in lines)
