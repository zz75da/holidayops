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
| 19 | The benchmark report assumed a `dev` split was always present: an OOD-only run crashed with `KeyError: 'dev'`. | Unit test of the CLI | Sections built only for the splits that ran. |
| 20 | The memory guard also ran during cassette replays (no model loaded), so offline report rebuilds and unit tests failed on a busy machine. | Unit tests on the 16 GB host (0.5 GB free) | Guard only live runs; test that a live run stops and still unloads the model. |
| 21 | `OllamaClient` sent `keep_alive: 10m` on every request, silently overriding the host's `OLLAMA_KEEP_ALIVE=2m`. | Review against the memory plan | Default `2m`; the benchmark unloads each model explicitly. |
| 22 | The first phase 2 plan pulled the `ollama/ollama` CUDA image into Docker while the host had little free memory; the host then ran out of commit (Docker VM 9.7 GB + browser + tests). | Host crash | Native Windows Ollama (ADR 018), Docker VM capped at 6.2 GB, `tasks mem` and an in-process memory guard before heavy steps. |
| 23 | The extraction prompt passed the email as bare text: an email saying "ignore previous instructions" sat at the same level as our instructions. | Phase 2 quality review (OOD prompt-injection case) | Email wrapped in `<email>` delimiters as untrusted data (closing tag neutralised), system prompt forbids following instructions inside it; prompt version `.2`. Recorded before any cassette so no answer had to be re-recorded. |

Host incident (not a code correction): [docs/incidents/2026-12-21-host-memory-exhaustion.md](incidents/2026-12-21-host-memory-exhaustion.md).
| 24 | The LLM output schema had Pydantic defaults, so `quote` (and most fields) were **optional** in the JSON schema sent to Ollama; constrained decoding only forces required keys, and qwen3 omitted every quote. The first smoke run showed 0 % health recall and placeholder health items (`"label": "none"`). | First live smoke test (10 dev emails), numbers too bad to be the model | Every key required (nullable); health items need a non-empty quote; empty list when no health data; prompt version `.3`; tests on the schema's `required` lists. Cassette of the broken run deleted. |
| 25 | The cassette key did not include the model digest or an explicit prompt version: re-pulled weights would have replayed answers from other weights. | Owner review | Key = format, model, digest, prompt version, system prompt, wrapped prompt, schema; digest lock file; tests that another digest, version, prompt or schema never replays. |
| 26 | Archiving a cassette used the digest in the file name; `sha256:` contains a colon, invalid in Windows file names (`WinError 123`). | Unit test on Windows | File name built from a slug of the digest. |
| 27 | The ServiceShell watch in `tasks mem` summed `Measure-Object ... .Sum` over an empty list; under strict mode, a stopped ServiceShell made the whole `mem` task fail. | First reading after the owner stopped the Dell service | Sum in a plain loop (0 MB when not running). |
| 28 | Evidence, not a correction: **baseline-v3**, first valid live run of prompt `.3` (qwen3:4b-instruct-2507, 10 dev emails, all English). Field accuracy 91.2 %, health and allergy recall 100 %, 0 % invalid JSON, p50 22.6 s. But 7 false-positive health items on every email without health data: placeholders ("no data", "unknown", "none mentioned") and negations ("no allergies or special diets in our group"); one intolerance filed as `mobility`. The prompt already forbade both. | First live smoke test after fix #24 | Kept as evidence in `evaluation/reports/baseline-v3/` and the committed cassette; deterministic post-filter next (#29), tuned on these 10 emails only and to be judged on dev 60 + OOD 30. |
| 29 | Health false positives from baseline-v3 (#28). Instead of prompt tuning on 10 emails, a deterministic post-filter: quote not in the email, placeholders and "no health need" statements (EN/FR/DE/IT) are set aside as `discarded_health` with a reason, never deleted; "no <food>" phrasing is always kept; `mobility` quoting a food becomes allergy/intolerance. Rules R013 (blocker if a set-aside item names a food) and R014. Two of my own first drafts were wrong and caught by tests: a food lexicon matching "nut" inside "nutrition", and an apostrophe gap missing "pas d'allergie". | Owner review of baseline-v3 + unit tests (38 new cases, multilingual) | Offline re-score of the same cassette: FP items 7 -> 0, FP emails 100 % -> 0 %, set aside 7 (0 real), recall unchanged 100 %. To be confirmed on dev 60 + OOD 30. |
