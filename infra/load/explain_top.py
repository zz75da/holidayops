"""EXPLAIN ANALYZE of the five most frequent API reads on a scaled database.

``python -m infra.load.explain_top`` (test PostgreSQL up: ``tasks.ps1 test-db``). A throwaway
database ``holidayops_explain`` is migrated, seeded with the demo data, then scaled with SQL
copies (requests, dossiers and tasks are the tables that grow with activity; reference data
does not). Each endpoint of the load mix is called in-process; the SQL it sends is captured
with its parameters and explained on the same data. The report goes to
``docs/readiness/explain-top5.md``; the database is dropped at the end.
"""

import argparse
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

from holidayops_api.config import Settings
from holidayops_api.demo import load_demo_requests
from holidayops_api.main import create_app
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_core.auth.tokens import TokenConfig, generate_rsa_keypair, issue_user_token
from holidayops_core.domain.enums import Role
from tests.support import testdb

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "docs" / "readiness" / "explain-top5.md"
DB_NAME = "holidayops_explain"
GROWING = ("request", "dossier", "service_task")

# Copies of the demo rows, spread over time so ordering and date filters are realistic.
SCALE_SQL = (
    """INSERT INTO ops.request (camp_id, category, status, extraction, min_confidence, model,
           latency_ms, created_at, updated_at)
       SELECT r.camp_id, r.category, r.status, r.extraction, r.min_confidence, r.model,
           r.latency_ms, now() - make_interval(mins => g), now()
       FROM ops.request r CROSS JOIN generate_series(1, :n) g""",
    """INSERT INTO ops.dossier (reference, client_id, channel_id, status, travel_start,
           travel_end, adults, children, created_by, created_at, updated_at)
       SELECT 'LD' || substr(md5(d.id::text || g::text), 1, 16), d.client_id, d.channel_id,
           d.status, d.travel_start + (g % 365), d.travel_end + (g % 365), d.adults,
           d.children, 'explain', now(), now()
       FROM ops.dossier d CROSS JOIN generate_series(1, :n) g""",
    """INSERT INTO ops.service_task (camp_id, dossier_id, request_id, department, title,
           description, priority, status, contains_health_ref, due_date, assignee, created_at,
           updated_at)
       SELECT t.camp_id, t.dossier_id, t.request_id, t.department, t.title, t.description,
           t.priority, t.status, t.contains_health_ref, t.due_date + (g % 365), t.assignee,
           now() - make_interval(mins => g), now()
       FROM ops.service_task t CROSS JOIN generate_series(1, :n) g""",
)


@contextmanager
def _captured(engine: Engine) -> Iterator[list[tuple[str, Any]]]:
    seen: list[tuple[str, Any]] = []

    def record(_conn: Any, _cursor: Any, statement: str, params: Any, *_: Any) -> None:
        seen.append((statement, params))

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


def _explain(engine: Engine, statement: str, params: Any) -> list[str]:
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS) {statement}", params).all()
        conn.rollback()
    return [r[0] for r in rows]


def _summary(plan: list[str]) -> tuple[str, str, list[str]]:
    """Root node, execution time and sequential scans of growing tables."""
    root = plan[0].split("  (")[0].strip()
    exec_time = next((p.split(":")[1].strip() for p in plan if "Execution Time" in p), "?")
    seq = sorted(
        {
            m.group(1)
            for p in plan
            if (m := re.search(r"Seq Scan on (\w+)", p)) and m.group(1) in GROWING
        }
    )
    return root, exec_time, seq


def _counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            t: int(conn.execute(text(f"SELECT count(*) FROM ops.{t}")).scalar_one())  # noqa: S608 -- fixed table names
            for t in GROWING
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--copies", type=int, default=2500)
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    db = testdb.create(name=DB_NAME)
    engine = create_engine(db.api_url)
    try:
        today = date.today()
        with Session(engine) as s:
            seed_reference(s)
            seed_demo(s, today)
            load_demo_requests(s)
            for sql in SCALE_SQL:
                s.execute(text(sql), {"n": args.copies})
            s.commit()
        with engine.connect() as conn:
            conn.execute(text("ANALYZE"))
            conn.commit()
        sizes = _counts(engine)
        private, public = generate_rsa_keypair(key_size=2048)
        key_file = ROOT / "perf-results" / "explain-jwt-public.pem"
        key_file.parent.mkdir(exist_ok=True)
        key_file.write_bytes(public)
        settings = Settings.model_validate(
            {"DATABASE_URL": db.api_url, "JWT_PUBLIC_KEY_PATH": str(key_file)}
        )
        client = TestClient(create_app(settings, engine=engine))

        def auth(role: Role, camps: list[str]) -> dict[str, str]:
            token = issue_user_token(
                private_key_pem=private,
                config=TokenConfig(),
                subject=f"explain.{role.value}",
                role=role,
                camps=camps,
            )
            return {"Authorization": f"Bearer {token}"}

        staff = auth(Role.RESERVATIONS, [])
        request_id = client.get("/v1/requests?limit=1", headers=staff).json()[0]["id"]
        later = today + timedelta(days=30)
        # The load mix (infra/load/locustfile.py), most frequent first.
        endpoints = [
            ("GET /v1/requests", "/v1/requests", staff),
            ("GET /v1/dossiers", "/v1/dossiers", staff),
            ("GET /v1/tasks", "/v1/tasks", auth(Role.HOUSEKEEPING, ["KOP"])),
            ("GET /v1/requests/{id}", f"/v1/requests/{request_id}", staff),
            (
                "GET /v1/stats/headcounts",
                f"/v1/stats/headcounts?date_from={today}&date_to={later}",
                auth(Role.PURCHASING, []),
            ),
        ]
        lines = [
            "# EXPLAIN ANALYZE: the five most frequent reads",
            "",
            "Generated by `python -m infra.load.explain_top` on a throwaway database scaled "
            f"with SQL copies ({args.copies} per demo row): "
            + ", ".join(f"{t} {n:,} rows" for t, n in sizes.items())
            + ". Each endpoint is called in-process; every statement it sends is explained "
            "with its real parameters. **Seq scan** lists sequential scans of the growing "
            "tables (reference tables are small by nature).",
            "",
            "| endpoint | statement | root node | execution | seq scan |",
            "|---|---|---|---|---|",
        ]
        details: list[str] = []
        for label, url, headers in endpoints:
            with _captured(engine) as seen:
                status = client.get(url, headers=headers).status_code
            if status != 200:
                raise RuntimeError(f"{url} answered {status}")
            for i, (statement, params) in enumerate(seen, start=1):
                if not statement.lstrip().upper().startswith("SELECT"):
                    continue
                plan = _explain(engine, statement, params)
                root, exec_time, seq = _summary(plan)
                lines.append(
                    f"| `{label}` | {i} | {root} | {exec_time} | {', '.join(seq) or '-'} |"
                )
                details += [
                    f"### `{label}`, statement {i}",
                    "",
                    "```sql",
                    " ".join(statement.split())[:1500],
                    "```",
                    "",
                    "```",
                    *plan,
                    "```",
                    "",
                ]
        args.out.write_text(
            "\n".join([*lines, "", "## Plans", "", *details]), encoding="utf-8", newline="\n"
        )
        print(f"-> {args.out}")
    finally:
        engine.dispose()
        testdb.drop(DB_NAME, db.admin_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
