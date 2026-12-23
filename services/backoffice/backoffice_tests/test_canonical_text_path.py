"""Quote offsets stay aligned on the whole path: worker body -> API -> database -> screen (ADR 026).

Each demo body is what the extraction worker POSTs (``request_email`` + the payload from the
recorded answers). It goes through ``POST /v1/requests`` with a worker key, is read back from
the database and the API, and is rendered by the Requests screen: the rendered email must be the
stored text character for character, and every exactly-quoted field and health item must be
highlighted at its offsets.
"""

import html
import re
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, update
from sqlalchemy.orm import Session

from holidayops_api.demo import demo_bodies
from holidayops_api.models import InboundEmail, Request, RequestHealth, ServiceAccount
from holidayops_api.security.api_keys import generate_api_key
from holidayops_bo.accounts.models import User
from holidayops_bo.api_client import ApiClient
from holidayops_core.domain.enums import Role
from holidayops_core.extraction.canonical import CANONICAL_TEXT_VERSION
from holidayops_core.permissions.actions import Action

from .conftest import UserFactory

pytestmark = pytest.mark.django_db

EMAIL_BODY = re.compile(r'<div class="email-body">(.*?)</div>', re.DOTALL)
TOKEN = re.compile(r'<mark class="q-(\w+)" title="[^"]*">(.*?)</mark>|([^<]+)', re.DOTALL)


@pytest.fixture
def screen_api(api_app: Any, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    http = TestClient(api_app)

    def factory(user: User, http_client: Any = None) -> ApiClient:
        return ApiClient(user, http=http)

    monkeypatch.setattr("holidayops_bo.requests.views.ApiClient", factory)
    return http


@pytest.fixture
def worker_key(api_engine: Engine) -> Iterator[str]:
    key = generate_api_key()
    name = f"path-worker-{uuid.uuid4().hex[:8]}"
    with Session(api_engine) as s:
        s.add(
            ServiceAccount(
                name=name,
                key_prefix=key.prefix,
                key_hash=key.key_hash,
                scopes=[Action.REQUEST_CREATE.value],
            )
        )
        s.commit()
    yield key.plaintext
    with Session(api_engine) as s:
        s.execute(delete(ServiceAccount).where(ServiceAccount.name == name))
        s.commit()


@pytest.fixture
def posted(screen_api: TestClient, worker_key: str, api_engine: Engine) -> Iterator[list[Any]]:
    """Every demo body POSTed as the worker would (fresh message ids), with its new id."""
    out = []
    for raw in demo_bodies():
        body = {**raw, "email": {**raw["email"], "message_id": f"<path-{uuid.uuid4()}@ex.org>"}}
        r = screen_api.post("/v1/requests", json=body, headers={"X-API-Key": worker_key})
        assert r.status_code == 201, r.text
        out.append((uuid.UUID(r.json()["id"]), body))
    yield out
    with Session(api_engine) as s:
        for rid, _ in out:
            email_id = s.scalar(select(Request.email_id).where(Request.id == rid))
            s.execute(delete(RequestHealth).where(RequestHealth.request_id == rid))
            s.execute(delete(Request).where(Request.id == rid))
            s.execute(delete(InboundEmail).where(InboundEmail.id == email_id))
        s.commit()


def _rendered(page: str) -> tuple[str, set[int]]:
    """The email text as rendered, and the character positions inside a highlight."""
    match = EMAIL_BODY.search(page)
    assert match, "no email body on the page"
    text, covered = "", set()
    for kind, marked, plain in TOKEN.findall(match.group(1)):
        piece = html.unescape(marked if kind else plain)
        if kind:
            covered.update(range(len(text), len(text) + len(piece)))
        text += piece
    return text, covered


def _exact_spans(body: dict[str, Any]) -> list[tuple[int, int, str]]:
    text = body["email"]["body_text"]
    items = [
        f
        for f in [*body["extraction"]["fields"].values(), *body["extraction"]["health"]]
        if isinstance(f, dict) and isinstance(f.get("start"), int)
    ]
    return [
        (f["start"], f["end"], f["quote"])
        for f in items
        if text[f["start"] : f["end"]] == f["quote"]
    ]


def test_offsets_align_from_worker_body_to_screen_highlight(
    make_user: UserFactory, posted: list[Any], api_engine: Engine, screen_api: TestClient
) -> None:
    client = Client()
    client.force_login(make_user(Role.RESERVATIONS))
    checked = 0
    for rid, body in posted:
        sent = body["email"]["body_text"]
        assert body["extraction"]["text_version"] == CANONICAL_TEXT_VERSION
        with Session(api_engine) as s:
            stored = s.scalar(select(InboundEmail.body_text).join(Request).where(Request.id == rid))
        assert stored == sent  # the database keeps the canonical text byte for byte
        text, covered = _rendered(client.get(f"/requests/{rid}/").content.decode())
        assert text == sent  # the screen shows the same characters, so offsets do not shift
        for start, end, quote in _exact_spans(body):
            assert set(range(start, end)) <= covered, (rid, quote)
            checked += 1
    assert checked >= 40  # 8 emails: fields and health items quoted exactly


def test_a_payload_from_another_text_version_is_not_highlighted(
    make_user: UserFactory, posted: list[Any], api_engine: Engine
) -> None:
    rid, body = posted[0]
    with Session(api_engine) as s:
        extraction = s.scalar(select(Request.extraction).where(Request.id == rid))
        s.execute(
            update(Request)
            .where(Request.id == rid)
            .values(extraction={**extraction, "text_version": "0"})
        )
        s.commit()
    client = Client()
    client.force_login(make_user(Role.RESERVATIONS))
    page = client.get(f"/requests/{rid}/").content.decode()
    assert "measured on another version of the email text" in page
    text, covered = _rendered(page)
    assert text == body["email"]["body_text"] and not covered
