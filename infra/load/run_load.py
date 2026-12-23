"""Load test: 50 Locust users against the API served by uvicorn on PostgreSQL.

``python -m infra.load.run_load`` (``tasks.ps1 load-test`` locally, under the memory guard;
"Deep gates" nightly in CI). Steps: fresh test database (migrations, reference and demo
data), throwaway RSA key pair and role tokens, a worker API key, the API as its own uvicorn
process (the container's command), then Locust headless. The budgets of
``docs/readiness/performance-budget.md`` are enforced on Locust's statistics: p95 of every
read route under 300 ms, of every write route under 800 ms, and no failed request (any 5xx,
or a 4xx where the role is allowed).

The context file holds test-only tokens signed by a key that dies with the run; it is
written under ``perf-results/`` (ignored by git) and deleted at the end.
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
READ_BUDGET_MS = 300
WRITE_BUDGET_MS = 800
OUT = ROOT / "perf-results"
LOCUST = ["uvx", "--from", "locust==2.48.0", "locust"]


@dataclass(frozen=True)
class RouteResult:
    name: str
    requests: int
    failures: int
    p95_ms: float
    budget_ms: int

    @property
    def ok(self) -> bool:
        return self.requests > 0 and self.failures == 0 and self.p95_ms < self.budget_ms


def budget_for(name: str) -> int:
    """Reads (GET) have the read budget, every other method the write budget."""
    return READ_BUDGET_MS if name.startswith("GET ") else WRITE_BUDGET_MS


def read_stats(path: Path) -> list[RouteResult]:
    """Per-route rows of Locust's ``*_stats.csv`` (the "Aggregated" row is left out)."""
    with path.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Name"] != "Aggregated"]
    return [
        RouteResult(
            name=r["Name"],
            requests=int(r["Request Count"]),
            failures=int(r["Failure Count"]),
            p95_ms=float(r["95%"]),
            budget_ms=budget_for(r["Name"]),
        )
        for r in rows
    ]


def verdict(results: list[RouteResult], expected: set[str]) -> list[str]:
    """Problems that fail the gate; an expected route that got no traffic is one."""
    problems = [
        f"{name}: no request recorded" for name in sorted(expected - {r.name for r in results})
    ]
    for r in results:
        if r.failures:
            problems.append(f"{r.name}: {r.failures} failed of {r.requests}")
        if r.p95_ms >= r.budget_ms:
            problems.append(f"{r.name}: p95 {r.p95_ms:.0f} ms, budget {r.budget_ms} ms")
    return problems


def render(results: list[RouteResult], problems: list[str], settings: dict[str, Any]) -> str:
    lines = [
        "# Load test",
        "",
        f"{settings['users']} users, spawn rate {settings['spawn_rate']}/s, "
        f"{settings['run_time']}, API by uvicorn on PostgreSQL. Budgets: reads p95 < "
        f"{READ_BUDGET_MS} ms, writes p95 < {WRITE_BUDGET_MS} ms, no failed request.",
        "",
        "| route | requests | failures | p95 (ms) | budget (ms) | result |",
        "|---|---|---|---|---|---|",
        *(
            f"| `{r.name}` | {r.requests} | {r.failures} | {r.p95_ms:.0f} | {r.budget_ms} "
            f"| {'pass' if r.ok else 'FAIL'} |"
            for r in results
        ),
        "",
        "Verdict: " + ("PASS" if not problems else "FAIL: " + "; ".join(problems)),
        "",
    ]
    return "\n".join(lines)


def _context(out: Path) -> tuple[Path, dict[str, str]]:
    """Fresh database, key pair, tokens and worker key; returns the context file and API env."""
    from sqlalchemy import create_engine, select  # noqa: PLC0415 -- project imports only here
    from sqlalchemy.orm import Session  # noqa: PLC0415 -- keeps budget helpers dependency-free

    from holidayops_api.demo import demo_bodies, load_demo_requests  # noqa: PLC0415 -- idem
    from holidayops_api.models import Dossier, Request, ServiceAccount  # noqa: PLC0415 -- idem
    from holidayops_api.security.api_keys import generate_api_key  # noqa: PLC0415 -- idem
    from holidayops_api.seed import seed_demo, seed_reference  # noqa: PLC0415 -- idem
    from holidayops_core.auth.tokens import (  # noqa: PLC0415 -- idem
        TokenConfig,
        generate_rsa_keypair,
        issue_user_token,
    )
    from holidayops_core.domain.enums import Role  # noqa: PLC0415 -- idem
    from holidayops_core.permissions.actions import Action  # noqa: PLC0415 -- idem
    from tests.support import testdb  # noqa: PLC0415 -- idem

    db = testdb.create()
    engine = create_engine(db.api_url)
    today = date.today()
    with Session(engine) as s:
        seed_reference(s)
        seed_demo(s, today)
        load_demo_requests(s)
        key = generate_api_key()
        s.add(
            ServiceAccount(
                name="load-worker",
                key_prefix=key.prefix,
                key_hash=key.key_hash,
                scopes=[Action.REQUEST_CREATE.value],
            )
        )
        s.commit()
        request_ids = [str(i) for i in s.scalars(select(Request.id))]
        dossier_ids = [str(i) for i in s.scalars(select(Dossier.id))]
    engine.dispose()
    private_pem, public_pem = generate_rsa_keypair(key_size=2048)
    public = out / "load-jwt-public.pem"
    public.write_bytes(public_pem)
    # Long enough for the whole run; the key dies with it.
    config = TokenConfig(ttl_seconds=3600)

    def token(role: Role, camps: list[str]) -> str:
        return issue_user_token(
            private_key_pem=private_pem,
            config=config,
            subject=f"load.{role.value}",
            role=role,
            camps=camps,
        )

    context = {
        "tokens": {
            "reservations": token(Role.RESERVATIONS, []),
            "housekeeping": token(Role.HOUSEKEEPING, ["KOP"]),
            "purchasing": token(Role.PURCHASING, []),
        },
        "worker_key": key.plaintext,
        "request_ids": request_ids,
        "dossier_ids": dossier_ids,
        "date_from": today.isoformat(),
        "date_to": (today + timedelta(days=30)).isoformat(),
        "request_bodies": [{k: v for k, v in b.items() if k != "scenario"} for b in demo_bodies()],
    }
    path = out / "load-context.json"
    path.write_text(json.dumps(context), encoding="utf-8")
    api_env = {
        **os.environ,
        "DATABASE_URL": db.api_url,
        "JWT_PUBLIC_KEY_PATH": str(public),
    }
    return path, api_env


def _wait_ready(url: str, timeout_s: float = 60) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:  # noqa: S310 -- local http URL
                if r.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"API not ready at {url} after {timeout_s:.0f} s")


EXPECTED = {
    "GET /v1/requests",
    "GET /v1/requests/{id}",
    "GET /v1/dossiers",
    "GET /v1/dossiers/{id}",
    "GET /v1/tasks",
    "GET /v1/stats/headcounts",
    "PUT /v1/purchasing/lead-times",
    "POST /v1/requests",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--spawn-rate", type=int, default=10)
    parser.add_argument("--run-time", default="60s")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    OUT.mkdir(exist_ok=True)
    context, api_env = _context(OUT)
    host = f"http://127.0.0.1:{args.port}"
    api_cmd = [sys.executable, "-m", "uvicorn", "--factory", "holidayops_api.main:app_factory"]
    # The container's command, on loopback (sys.executable: this environment's uvicorn).
    api = subprocess.Popen(  # noqa: S603 -- fixed argument list, no shell
        [*api_cmd, "--host", "127.0.0.1", "--port", str(args.port), "--log-level", "warning"],
        cwd=ROOT,
        env=api_env,
    )
    try:
        _wait_ready(f"{host}/health")
        subprocess.run(  # noqa: S603 -- fixed argument list, no shell
            [
                *LOCUST,
                *("-f", str(ROOT / "infra/load/locustfile.py"), "--headless", "--only-summary"),
                *("-u", str(args.users), "-r", str(args.spawn_rate), "-t", args.run_time),
                *("--host", host, "--csv", str(OUT / "load")),
            ],
            cwd=ROOT,
            env={**os.environ, "LOAD_CONTEXT": str(context)},
            check=False,  # Locust exits 1 on any failure; the verdict below says why.
        )
    finally:
        api.terminate()
        api.wait(timeout=30)
        context.unlink(missing_ok=True)
    stats = OUT / "load_stats.csv"
    if not stats.exists():
        print("load test: FAIL, Locust wrote no statistics (see its output)", file=sys.stderr)
        return 1
    results = read_stats(stats)
    problems = verdict(results, EXPECTED)
    settings = {"users": args.users, "spawn_rate": args.spawn_rate, "run_time": args.run_time}
    (OUT / "load-test.md").write_text(
        render(results, problems, settings), encoding="utf-8", newline="\n"
    )
    for p in problems:
        print(f"FAIL {p}", file=sys.stderr)
    print(f"load test: {'PASS' if not problems else 'FAIL'} -> {OUT / 'load-test.md'}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
