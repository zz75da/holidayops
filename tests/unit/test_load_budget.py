"""Load-test budget gate: route classification, CSV reading and the verdict."""

from pathlib import Path

from infra.load import run_load

HEADER = "Type,Name,Request Count,Failure Count,Median Response Time,95%\n"


def _stats(tmp_path: Path, rows: list[str]) -> Path:
    path = tmp_path / "load_stats.csv"
    path.write_text(HEADER + "".join(r + "\n" for r in rows), encoding="utf-8")
    return path


def test_reads_and_writes_get_their_budget() -> None:
    assert run_load.budget_for("GET /v1/requests") == 300
    for name in ("POST /v1/requests", "PUT /v1/purchasing/lead-times", "PATCH /v1/tasks/{id}"):
        assert run_load.budget_for(name) == 800


def test_within_budget_passes_and_aggregate_row_is_ignored(tmp_path: Path) -> None:
    results = run_load.read_stats(
        _stats(
            tmp_path,
            [
                "GET,GET /v1/requests,800,0,20,59",
                "POST,POST /v1/requests,138,0,110,160",
                ",Aggregated,938,0,22,140",
            ],
        )
    )
    assert [r.name for r in results] == ["GET /v1/requests", "POST /v1/requests"]
    assert run_load.verdict(results, {"GET /v1/requests", "POST /v1/requests"}) == []


def test_slow_failing_or_missing_routes_fail(tmp_path: Path) -> None:
    results = run_load.read_stats(
        _stats(
            tmp_path,
            [
                "GET,GET /v1/requests,800,0,20,300",  # at the budget is over it
                "POST,POST /v1/requests,138,2,110,160",  # e.g. two 5xx
            ],
        )
    )
    problems = run_load.verdict(results, {"GET /v1/requests", "POST /v1/requests", "GET /v1/tasks"})
    assert any("GET /v1/tasks: no request recorded" in p for p in problems)
    assert any("GET /v1/requests: p95 300 ms" in p for p in problems)
    assert any("POST /v1/requests: 2 failed" in p for p in problems)
    assert not any(r.ok for r in results)
    text = run_load.render(results, problems, {"users": 50, "spawn_rate": 10, "run_time": "60s"})
    assert "Verdict: FAIL" in text and "| FAIL |" in text
