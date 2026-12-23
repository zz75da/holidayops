# Performance budget

Budgets for the local deployment (one API process, one PostgreSQL 16). Each one has a gate
and current evidence; a change that breaks a budget fails the gate rather than lowering it.

| area | budget | gate | evidence (2026-12-23) |
|---|---|---|---|
| API reads | p95 < 300 ms at 50 users | Locust load test, nightly "Deep gates" (`infra/load/run_load.py`); `tasks.ps1 load-test` locally | p95 41–59 ms per route, 0 failures of 2,673 requests (local run, below) |
| API writes | p95 < 800 ms at 50 users | same | `POST /v1/requests` p95 160 ms, `PUT /v1/purchasing/lead-times` 49 ms |
| API errors under load | 0 failed requests (no 5xx, no unexpected 4xx) | same, and the performance smoke (`tests/perf`, no 5xx at 50 concurrent requests per route) | 0 |
| SQL per request | constant with data size, at most 8 statements | `tests/integration/test_query_counts.py` (every CI run) | lists 3–7 statements before and after adding rows; details 5 and 7 |
| SQL plans | no full scan + sort of a growing table on a hot route | `python -m infra.load.explain_top` → [explain-top5.md](explain-top5.md) (reviewed per schema change) | after migration 0004: requests list 30.6 → 0.22 ms, dossiers 1.09 → 0.09 ms at 25k / 7.5k rows |
| Back-office pages | LCP < 2.5 s, CLS < 0.1, TBT < 200 ms, accessibility ≥ 0.9 (median of 3, desktop preset) | Lighthouse CI on the request list and detail, nightly (`infra/web/lighthouserc.json`) | first result: next nightly run (see merge-readiness) |
| Extraction worker | latency and memory from the benchmark: qwen3 4B (prompt .6) p50 32.2 s / p95 44.1 s per email on dev, 29.7 / 35.8 s on OOD, 4 GB GPU; host RAM guard ≥ 2 GB free | `tasks.ps1 bench-llm` (memory guard, exit 2 aborts) | [model card](../model-card.md), `evaluation/reports/` |

## Why these numbers

- **300 / 800 ms**: staff screens make one or two API calls per page; 300 ms leaves the page
  well inside the 2.5 s LCP budget. Writes include rule evaluation and audit events.
- **50 users**: every staff member of the six resorts at once, with margin; the worker posts
  about one request per user every two seconds in the mix, far above the real email rate.
- **Desktop preset**: the back office is a staff desktop tool; mobile is not a target.
- **Worker**: extraction is offline from the request path (a human validates every request),
  so its budget is throughput on the target GPU, not interactive latency.

## Load mix (`infra/load/locustfile.py`)

Staff (weight 9): request list ×4, request detail ×2, dossier list ×2, dossier detail ×1,
tasks ×2, headcounts ×1, lead-time update ×1; worker (weight 1): new request with a unique
message id. Waits 0.5–1.5 s (staff), 1–3 s (worker).

## Local run, 2026-12-23 (Windows 11, test PostgreSQL in Docker, uvicorn 1 process)

| route | requests | failures | p95 (ms) | budget (ms) |
|---|---|---|---|---|
| `GET /v1/dossiers` | 381 | 0 | 45 | 300 |
| `GET /v1/dossiers/{id}` | 202 | 0 | 50 | 300 |
| `GET /v1/requests` | 801 | 0 | 59 | 300 |
| `GET /v1/requests/{id}` | 371 | 0 | 42 | 300 |
| `GET /v1/stats/headcounts` | 217 | 0 | 41 | 300 |
| `GET /v1/tasks` | 385 | 0 | 42 | 300 |
| `POST /v1/requests` | 138 | 0 | 160 | 800 |
| `PUT /v1/purchasing/lead-times` | 178 | 0 | 49 | 800 |

The load test runs the API as its own uvicorn process (the container's command) rather than
the Compose core stack: same server and database, without building images in the nightly job
or holding the Docker VM's memory locally. The Compose stack adds only the network hop.

## Faults (reliability)

| fault | expected behaviour | test |
|---|---|---|
| PostgreSQL unreachable | 503 + `Retry-After`, short message, no stack trace or driver text; `/health/ready` 503, `/health` 200 | `tests/unit/test_faults.py` |
| Connection killed / database restarted | recovers by itself (pool pre-ping); never a 500 | `tests/integration/test_faults.py` |
| Ollama unreachable | extraction fails visibly (`ok` false, reason kept), nothing invented, request goes to a human | `tests/unit/test_faults.py`; no worker queue yet (open risk) |
| Malformed or oversized email | 422 naming the field, 413 above 1 MiB, no stack trace | `tests/integration/test_faults.py`, `tests/unit/test_http_hardening.py` |
| Business API down (back office) | page says "Business API unavailable" | `backoffice_tests/test_dashboard.py` |
