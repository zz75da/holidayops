# AI validation log

Corrections made to AI-generated code (Claude Code) after review, tests, linters or running
the stack. Each entry: what was wrong, how it was found, the fix. The point is to show that
generated code is verified, not trusted.

## Phase 1: Foundation

| # | Problem in generated code | Found by | Fix |
|---|---|---|---|
| 1 | **Design flaw (privacy):** the first design stored extracted allergies inside `request.extraction` (JSONB) and kept the raw email readable by Django's DB role, so health data would have leaked to every role allowed to view requests. | Design review while writing the requests router | Health part split into `ops.request_health`; `inbound_email` and `request_health` not granted to `backoffice_app`; email body returned only to roles with `full` health access; tests for each role. |
| 2 | `REVOKE ... ON DATABASE CURRENT` is not valid PostgreSQL syntax. | Review before the first run | `DO` block with `format('%I', current_database())`. |
| 3 | Import cycle: `auth.principal` -> `permissions` package `__init__` (re-exports) -> `permissions.policy` -> `auth.principal`. | Review | `permissions/__init__.py` re-exports nothing; import from submodules. |
| 4 | `Traveller` had no `client` relationship, but the seed used `Traveller(client=...)`. | First seed run (`TypeError`) | Added the relationship. |
| 5 | The pytest PostgreSQL was a Compose profile, but Compose interpolates every service's variables, so it failed without `.env` (fresh clone, CI). | First `docker compose up` | Separate `docker-compose.test.yml` without variables. |
| 6 | Loop variable `kind` reused for seasons (`SeasonKind`) and channels (`ChannelKind`) in the seed. | mypy strict | Renamed to `channel_kind`. |
| 7 | `assert` used for type narrowing in the permission policy (stripped under `python -O`). | ruff (S101) | Explicit check raising `ValueError`; policy refactored. |
| 8 | `pytest_django.fixtures.SettingsWrapper` does not exist in the installed pytest-django. | Test collection error | Typed as `Any`. |
| 9 | Two test packages named `tests` (root and back-office) collided. | pytest `ImportPathMismatchError` | Back-office tests renamed `backoffice_tests`. |
| 10 | Static assets lived outside any Django app and `STATICFILES_DIRS` was missing: `collectstatic` skipped them and the login page returned **500 in Docker** (tests passed because they use the non-manifest storage). | Smoke test of the running stack | `STATICFILES_DIRS`; regression test with the static finders. |
| 11 | The pre-`up` memory warning compared with Windows free memory, which the WSL2 VM has already reserved (false alarm at 0.5 GB free). | Running `tasks up core` | Compare with Docker's VM memory (`docker info`). |
| 12 | `HTTP_422_UNPROCESSABLE_ENTITY` is deprecated in Starlette 1.x. | Test warnings | `HTTP_422_UNPROCESSABLE_CONTENT`. |

## Phase 2: Emails & AI

| # | Problem in generated code | Found by | Fix |
|---|---|---|---|
| 13 | The health keyword safety net missed accent-free writing ("vegetarien"), so an email typed without accents could hide a dietary need from the reviewer. | Dataset-wide test (`test_health_mentions_cover_every_gold_health_item`) | Accent-insensitive matching on both the text and the stems. |
| 14 | The first extractor used a builder class, a late import (`noqa: E402`) and an `assert` for type narrowing. | Self-review before tests | Single `Extractor` class with typed private methods. |
| 15 | The generator tagged `closed_camp` for camps that never close (fallback to an open stay), which would have mislabelled rule R006 in the evaluation. | Review of the generator | Closed stays only drawn for camps with a closure; test checks tag == real closure overlap. |
| 16 | Generated emails: modifications started with two greetings; German "für 1 Erwachsener" (wrong case); "my wife and I" whatever the writer. | Reading samples in each language | One greeting; accusative "einen Erwachsenen"; couple phrase follows the writer's gender. |
| 17 | The review CSV mixed CRLF row ends with LF inside cells, which the `mixed-line-ending` hook would rewrite. | Review before commit | LF throughout (Excel reads it). |
| 18 | `rules.engine` built a list of field and health groundings with an inferred element type too narrow for both. | mypy strict | Annotated as `list[tuple[str, Grounding]]`. |
