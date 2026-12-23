"""Performance smoke (deep gate): 50 concurrent requests on each main ``/v1`` read endpoint.

Opt-in (``HOLIDAYOPS_PERF=1``; CI workflow "Deep gates"). The API runs in-process (ASGI) on the
test PostgreSQL with its real connection pool, seeded with the reference and demo data. Each
endpoint gets 50 requests at once; the test records p50/p95 latency and the error rate per
endpoint in ``perf-results/perf-smoke.json`` and fails on any 5xx. The budgets (p95 < 300 ms
on reads) are reported here and enforced by the load test of package 2 on the real stack:
in-process timings share one event loop with the client, so they are an upper bound.
"""

import asyncio
import json
import statistics
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.config import Settings
from holidayops_api.demo import load_demo_requests
from holidayops_api.main import create_app
from holidayops_api.models import Dossier, Request
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_core.domain.enums import Role
from tests.support.testdb import TestDatabase

CONCURRENCY = 50
RESULTS = Path("perf-results/perf-smoke.json")
READ_BUDGET_MS = 300


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


async def _burst(client: httpx.AsyncClient, url: str, headers: dict[str, str]) -> dict[str, Any]:
    async def one() -> tuple[int, float]:
        start = time.perf_counter()
        r = await client.get(url, headers=headers)
        return r.status_code, (time.perf_counter() - start) * 1000

    results = await asyncio.gather(*(one() for _ in range(CONCURRENCY)))
    codes = [c for c, _ in results]
    times = [t for _, t in results]
    return {
        "requests": len(results),
        "p50_ms": round(statistics.median(times), 1),
        "p95_ms": round(_percentile(times, 0.95), 1),
        "max_ms": round(max(times), 1),
        "errors": sum(c >= 400 for c in codes),
        "server_errors": sum(c >= 500 for c in codes),
        "status_codes": sorted(set(codes)),
    }


@pytest.mark.integration
def test_fifty_concurrent_reads_per_endpoint(
    test_database: TestDatabase,
    api_engine: Engine,
    jwt_public_key_file: Path,
    auth_headers: TokenFactory,
) -> None:
    with Session(api_engine) as s:
        seed_reference(s)
        seed_demo(s, date.today())
        load_demo_requests(s)
        s.commit()
        request_id = s.scalar(select(Request.id).limit(1))
        dossier_id = s.scalar(select(Dossier.id).limit(1))
    settings = Settings.model_validate(
        {"DATABASE_URL": test_database.api_url, "JWT_PUBLIC_KEY_PATH": str(jwt_public_key_file)}
    )
    app = create_app(settings, engine=api_engine)
    reservations = auth_headers(Role.RESERVATIONS)
    today = date.today()
    endpoints = {
        "/v1/requests": reservations,
        f"/v1/requests/{request_id}": reservations,
        "/v1/dossiers": reservations,
        f"/v1/dossiers/{dossier_id}": reservations,
        "/v1/tasks": auth_headers(Role.HOUSEKEEPING, ["KOP"]),
        f"/v1/stats/headcounts?date_from={today}&date_to={today + timedelta(days=30)}": (
            auth_headers(Role.PURCHASING)
        ),
        "/v1/camps": reservations,
    }

    async def run() -> dict[str, Any]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://perf") as client:
            await client.get("/health")  # warm-up
            return {url: await _burst(client, url, h) for url, h in endpoints.items()}

    results = asyncio.run(run())
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(
        json.dumps(
            {"concurrency": CONCURRENCY, "read_budget_ms": READ_BUDGET_MS, "endpoints": results},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for url, r in results.items():
        print(f"{url}: p50 {r['p50_ms']} ms, p95 {r['p95_ms']} ms, errors {r['errors']}")
    assert all(r["server_errors"] == 0 for r in results.values()), results
    assert all(r["errors"] == 0 for r in results.values()), results  # roles chosen to be allowed
