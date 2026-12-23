"""Concurrent writes on PostgreSQL (ISO 25010 reliability, performance-budget.md).

The 50-user load test of 23 December got a 500 from ``PUT /v1/purchasing/lead-times``: two
requests for a new (camp, diet) pair both found no row and both inserted, and the second one
hit the unique constraint. Here the API runs with its own engine and pool (real commits, as in
production) and many requests race on the same new pair behind a barrier.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from conftest import TokenFactory
from holidayops_api.config import Settings
from holidayops_api.main import create_app
from holidayops_core.domain.enums import Role
from tests.support.testdb import TestDatabase

pytestmark = pytest.mark.integration

WRITERS = 12
CAMP = "KOP"
DIET = "no_alcohol"  # no camp-specific row is seeded for it


def test_concurrent_lead_time_writes_on_a_new_pair_never_fail(
    test_database: TestDatabase, jwt_public_key_file: Path, auth_headers: TokenFactory
) -> None:
    settings = Settings.model_validate(
        {"DATABASE_URL": test_database.api_url, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    app = create_app(settings)
    headers = auth_headers(Role.PURCHASING, subject="purchasing")
    barrier = threading.Barrier(WRITERS)

    def put(days: int) -> int:
        client = TestClient(app, raise_server_exceptions=False)
        body = {"camp_code": CAMP, "diet_code": DIET, "lead_days": days, "note": "race"}
        barrier.wait(timeout=30)
        return client.put("/v1/purchasing/lead-times", json=body, headers=headers).status_code

    admin = create_engine(test_database.api_url)  # the schema owner, on the test database
    delete = text(
        "DELETE FROM ops.diet_lead_time WHERE diet_code = :diet"
        " AND camp_id = (SELECT id FROM ops.camp WHERE code = :camp)"
    )
    try:
        with ThreadPoolExecutor(max_workers=WRITERS) as pool:
            codes = list(pool.map(put, range(1, WRITERS + 1)))
        assert codes == [200] * WRITERS
        with admin.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT lead_days, is_assumption FROM ops.diet_lead_time"
                    " WHERE diet_code = :diet"
                    " AND camp_id = (SELECT id FROM ops.camp WHERE code = :camp)"
                ),
                {"diet": DIET, "camp": CAMP},
            ).all()
        assert len(rows) == 1  # one row, the last write wins
        assert rows[0].lead_days in range(1, WRITERS + 1)
        assert rows[0].is_assumption is False
    finally:
        with admin.begin() as conn:
            conn.execute(delete, {"diet": DIET, "camp": CAMP})
        admin.dispose()
        app.state.engine.dispose()
