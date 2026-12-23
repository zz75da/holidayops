"""No N+1 queries: a list endpoint runs the same number of SQL statements whatever its size.

Every statement the API sends goes through the test connection, so a cursor listener counts
them. Each endpoint is called on the seeded data, then again after the API itself added more
dossiers and requests; the count must not change (a per-row query would add one per row) and
must stay under a small bound (performance-budget.md, "SQL").
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, event
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.demo import demo_bodies, load_demo_requests
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_core.domain.enums import Role
from tests.integration.test_api_dossiers import new_dossier

pytestmark = pytest.mark.integration

MAX_STATEMENTS = 8  # auth + list + its eager loads; far below one per row
TODAY = date.today()


@contextmanager
def _counting(connection: Connection) -> Iterator[list[str]]:
    statements: list[str] = []

    def record(*args: Any) -> None:
        statements.append(str(args[2]))  # (conn, cursor, statement, ...)

    event.listen(connection, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(connection, "before_cursor_execute", record)


def _iso_week(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def _lists(auth_headers: TokenFactory) -> dict[str, dict[str, str]]:
    later = TODAY + timedelta(days=60)
    return {
        "/v1/requests": auth_headers(Role.RESERVATIONS),
        "/v1/dossiers": auth_headers(Role.RESERVATIONS),
        "/v1/tasks": auth_headers(Role.HOUSEKEEPING, ["KOP"]),
        f"/v1/stats/headcounts?date_from={TODAY}&date_to={later}": auth_headers(Role.PURCHASING),
        f"/v1/purchasing/diet-counts?camp_code=KOP&week={_iso_week(TODAY)}&weeks=8": (
            auth_headers(Role.PURCHASING)
        ),
        "/v1/purchasing/lead-times": auth_headers(Role.PURCHASING),
    }


def _measure(
    client: TestClient, connection: Connection, url: str, headers: dict[str, str]
) -> tuple[int, int]:
    with _counting(connection) as statements:
        r = client.get(url, headers=headers)
    assert r.status_code == 200, (url, r.text)
    body = r.json()
    return len(statements), len(body) if isinstance(body, list) else 0


def test_list_endpoints_do_not_query_per_row(
    client: TestClient,
    connection: Connection,
    db: Session,
    auth_headers: TokenFactory,
    service_key: str,
) -> None:
    seed_reference(db)
    seed_demo(db, TODAY)
    load_demo_requests(db)
    db.commit()
    lists = _lists(auth_headers)
    before = {url: _measure(client, connection, url, h) for url, h in lists.items()}

    reservations = auth_headers(Role.RESERVATIONS)
    for i in range(6):
        r = client.post("/v1/dossiers", json=new_dossier("KOP", 20 + i), headers=reservations)
        assert r.status_code == 201, r.text
    for body in demo_bodies()[:6]:
        new = {k: v for k, v in body.items() if k != "scenario"}
        new["email"] = {**new["email"], "message_id": f"<qc-{uuid.uuid4()}@example.org>"}
        r = client.post("/v1/requests", json=new, headers={"X-API-Key": service_key})
        assert r.status_code == 201, r.text
    after = {url: _measure(client, connection, url, h) for url, h in lists.items()}

    for url in lists:
        (n_before, rows_before), (n_after, rows_after) = before[url], after[url]
        print(f"{url}: {n_before} -> {n_after} statements, {rows_before} -> {rows_after} rows")
        assert n_after == n_before, (url, before[url], after[url])
        assert n_after <= MAX_STATEMENTS, (url, n_after)
    # The growth is real where it can be: more rows, same statements.
    assert after["/v1/requests"][1] > before["/v1/requests"][1]
    assert after["/v1/dossiers"][1] > before["/v1/dossiers"][1]


def test_detail_endpoints_stay_bounded(
    client: TestClient, connection: Connection, db: Session, auth_headers: TokenFactory
) -> None:
    seed_reference(db)
    seed_demo(db, TODAY)
    load_demo_requests(db)
    db.commit()
    headers = auth_headers(Role.RESERVATIONS)
    request_id = client.get("/v1/requests", headers=headers).json()[0]["id"]
    dossier_id = client.get("/v1/dossiers", headers=headers).json()[0]["id"]
    for url in (f"/v1/requests/{request_id}", f"/v1/dossiers/{dossier_id}"):
        with _counting(connection) as statements:
            assert client.get(url, headers=headers).status_code == 200
        print(f"{url}: {len(statements)} statements")
        assert len(statements) <= MAX_STATEMENTS, (url, statements)
