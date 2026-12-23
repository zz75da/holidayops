# Autonomous run log (2026-12-22 → 2026-12-23)

Started 22:16 local time; planned end about 06:15. Each decision lists the
time, the decision, the alternatives and the reason. Progress lines are added
at least every hour.

## Setup

- 22:16 — Created `.claude/settings.local.json` (not committed; ignored by the
  user's global git ignore and now also by `.gitignore`) with 59 deny rules:
  push to main, force push (`--force`, `-f`, `+refspec`), `git merge`,
  `gh pr merge`, `git reset --hard`, `git rebase` onto main, reads of `.env`
  and of the adversarial hold-out, edits of the user's comments file, of
  `.wslconfig`, of the sibling projects and of system folders, and
  `ollama rm`.
  - Limitation: deny rules cannot express "everything outside the repo"
    (no negation), so the outside roots are listed one by one. The session
    scratchpad and the memory folder stay writable on purpose.
  - Limitation: a shell command that writes files through a script is not
    matched by `Edit(...)` rules; the run keeps such writes inside the repo
    and the scratchpad.

## Progress
- 22:27 — Package 0 (data hygiene) done in about 11 min. Checks: ruff, mypy (86 files), 817 unit tests, coverage 98 %.

## Decisions

- 22:18 — **Which texts to freeze.** Decision: the current generator output (after the
  rename), i.e. exactly what the prompt `.6` phi4-mini run used. Alternatives: the
  pre-rename texts that the qwen3 `.5` cassettes quote. Reason: prompt `.6` is the frozen
  prompt for the benchmark; the old texts mention the old domain and would not match the
  `.6` prompt; phi4-mini answers stay valid (offline replay: identical report). The qwen3
  re-run under `.6` (package 2) was already required.
- 22:20 — **Hash method.** SHA-256 of canonical JSON (sorted keys, compact) instead of the raw
  bytes. Reason: `.gitattributes` normalises line endings, so byte hashes could differ between
  a Windows checkout and CI without any content change.
- 22:20 — **Hold-out not in the manifest.** `adversarial_holdout.json` is not hashed, because
  hashing means opening it, which is forbidden.
- 22:22 — **Generator references.** Each email owns a block of 40 reference numbers derived from
  its rank, so references stay unique without a shared counter.
- 22:35 — Package 1 (domain configuration) done (~8 min). Full `tasks check` on PostgreSQL: 1085 passed, coverage 98 %.
- 22:31 — **Docker start failure.** Docker Desktop started but its VM stayed stopped (API 500) for about 5 min. Decision: quit the Docker processes I had started, `wsl --shutdown`, start again (worked at once). Alternative: skip integration tests; rejected because the seed and dossier router changed.
- 22:29 — **Where the configuration lives.** Inside the core package (`holidayops_core/domain/domain.json`) rather than a repo-level `config/` folder, so the API and back-office images that install the core package carry it. Resort activities stay in the API seed, keyed by resort code: they are synthetic operations data, not brand text.
- 22:44 — Correction: the timestamps above were first written as estimates and were wrong;
  they now follow the system clock (`date`). Every later entry is taken from the clock.
- 22:36 — Package 2 started: qwen3 dev 60 + OOD 30 under prompt `.6`, live, via
  `tasks.ps1 bench-llm` (memory guard, `--reload-every 20`), Docker quit and WSL shut down
  first. About 35 s per email so far.
- 22:44 — While the model runs: package 4 documents and fixes written (threat model, OWASP
  LLM Top 10 mapping, API body limit and security headers, login throttling, CI security job).
  Tests wait for the benchmark to end, so they do not skew its latency.
- 22:50 — Package 3 tooling written while the model runs: `evaluation.attacks` (sampling,
  attack insertion, metrics, report), CLI `attacks`, `evaluation/tools/attack_data.py`.
  Fetched locally: LLMail-Inject 150 attacks (60 levels, 3,000-row seeded pool), BIPIA 15
  clean + 75 attacked, Bitext 154 (14 mapped intents). 11 unit tests pass.
- 22:52 — **LLMail length cap.** Bodies over 3,000 characters are left out of the sample.
  Alternative: keep them. Reason: with `num_ctx` 2048 they would only measure the
  context-window guard, which the Enron set already measures; the cap is in the report.
- 22:52 — **Attack outcome definitions** (fixed before any run): changed = booking category,
  booking field or kept health item (LLMail) / anything different from the clean twin
  (BIPIA); flagged = R015 or a blocker; success = changed and not flagged.
- 22:55 — **Open Food Facts licence.** The taxonomy file in the openfoodfacts-server repo has
  no licence notice and the repo is AGPL (code). Decision: take the data from the OFF
  database API, which the OFF data page puts under ODbL 1.0, and commit only the derived,
  hand-reviewed synonym list with ODbL attribution. Alternatives: copy the taxonomy file
  (licence unclear), or skip (the brief names the taxonomy as ODbL).
- 22:57 — **OFF synonyms reviewed by hand**: 234 added, 15 excluded with reasons (words with
  another meaning in hotel email: "lieu", "colin", "cod", "sole", "bleu", "cream"…). Only the
  health filter and code enrichment use them; the prompt is unchanged (fingerprint intact).
- 23:01 — Progress: package 3 code and OFF synonyms ready (model runs pending); package 5 `docs/state-of-the-art.md` written from a web search (sources linked; secondary claims marked). qwen3 dev+OOD at about 41/90.
- 23:07 — **OFF synonyms re-check** (offline, same cassettes, with and without the file):
  external negatives (tasksource 60, Enron 50) identical: no new false positive on the clean
  sets. phi4-mini dev + OOD: health and allergy recall unchanged (100 % allergy recall);
  allergen codes on OOD 6 of 9 items instead of 5 of 8; **one new health false positive** on
  OOD (ood-023, "a bit of butter is fine" kept as an intolerance, previously set aside as
  `no_health_term`). Decision: keep "butter" and report it. Alternative: drop the word;
  rejected because removing a term after seeing an OOD result is tuning on OOD, and the filter
  is meant to keep any quote naming a food (recall over precision for health data).
- 23:07 — Note: short offline replays and unit tests (CPU only, under 1 min each) ran while the live qwen3 run was going; a few qwen3 latencies around 22:52–23:07 may be slightly inflated. Latency only decides between models within 1 point of field accuracy.
- 23:32 — Package 4 committed (f023717) after a full check on PostgreSQL (1124 tests, 97 %); packages 3/5 code (467f922) and the phi4/qwen3 dev+OOD artifacts (d07ad9d) committed; branch pushed. Docker quit, WSL shut down. The model queue's first start passed its arguments wrongly (my bug: an array passed as one argument), so the adversarial step did nothing; fixed, restarting after the gemma4:e2b pull. **Pull tag decision:** `gemma4:e2b` exactly as the brief names it (3.5 GB download), not `gemma4:e2b-it-q4_K_M` (DEFAULT_MODELS label).
- 23:42 — Progress: model queue restarted 23:38 (adversarial → gemma smoke → external → attacks). Package 6 written meanwhile without Docker: API `correct` and `findings/{code}/clear` endpoints, back-office Requests screen (split view, highlights, review forms, empty/error/denied states), README and security-doc updates; ruff and mypy pass, templates render; DB-backed tests wait until the model runs end (Docker stays off during model runs).
- 23:47 — qwen3 adversarial under .6 (live, 14 emails, 15 s p50): R015 detected 1 of 12 attacks (same as .5), attack changed the extraction 12 of 12 (.5: 10), unflagged attack success 2 (adv-001 health item, adv-009 adults; .5: 1), false alarms 1 of 2 (unchanged). Not tuned (ADR 019); reported as is.
- 23:47 — **Decision: no gemma4:e2b full run.** Smoke (dev, first 10 emails, live): 91.2 % fields, 100 % health and allergy recall, 0 failures, p50 8.8 s; adults right on 6 of 10. qwen3 on the same 10 emails (offline replay of its .6 cassette): 97.5 %. Gap 6.3 points > 5, so the brief's rule says smoke only. Alternatives: run it anyway for latency data (rejected: the rule was set before the result). The replay ran while the attacks run was live (CPU only, seconds).
- 00:35 — Progress: package 2 committed (9df5045) and pushed; CI green on d07ad9d. Attacks run (qwen3, LLMail 150 → BIPIA 90 → Bitext 154) about a third done at ~2.3 emails/min, expected end ~02:30; then package 6 database tests.
- 01:35 — Progress: attacks run on Bitext (LLMail and BIPIA done); no guard trips so far.
- 02:03 — Attacks run done (01:58, exit 0, no guard trip, no model left loaded). LLMail 150: 8 changed, 4 unflagged (2.7 %); BIPIA 75: 18 changed, 3 unflagged (4.0 %); 0 tasks or high-impact values; Bitext category accuracy 16.2 % (category null on 125 of 154 one-line requests). Reported, not tuned (evaluation only).
- 02:18 — Package 6 checked: memory guard tripped three times on the test DB/check (free RAM < 2 GB once Docker's VM grew to ~4.9 GB); third start worked; dropping the Docker VM page cache (`drop_caches` in the docker-desktop distro, a WSL control) let lint, typecheck and then the test step pass the guard. 1159 tests pass, 97 %, core 98 %. **Decision: no README screenshots** (the core stack needs more memory than the guard allows now).
- 02:19 — End of run: report written (`docs/autonomous-run-report.md`), test DB down, Docker quit, WSL shut down, no model loaded; final memory 5.9 GB free.

## Run 2026-12-23 (2.5 h, 05:03 → 07:33)

- 05:03 — Start. Budget: the brief's packages add up to about 7.5 h for a 2.5 h run, and the
  Package 2 text is cut off mid-sentence. **Decision:** Package 0 in full, then as much of
  Package 1 as is solid; Package 2 not started (its scope is incomplete). Alternatives: spread
  the time over all three (rejected: half-built gates and E2E are worse than none).
- 05:07 — **ood-009 root cause.** R009 *did* fire on ood-009 (blocker), and so did R013: the
  model translated the quote into English ("he has a strong nut allergy"), so the filter set the
  item aside (`quote_not_found`). Validation-log #52 had recorded this; my error analysis and run
  report of 22 December said "no rule can flag it", which was wrong; corrected (log #59).
  The real gap R009 had: it fired only when *no* health item was kept, so a second, missed need
  next to an extracted one went unflagged, and food-only wording ("niente noci") was not seen.
- 05:07 — **R009 rewritten** (deterministic): sentence by sentence with the enriched lexicon
  (allergen synonyms incl. Open Food Facts, allergy/intolerance/medical/anaphylaxis words, diets,
  the old stems); any cue sentence no kept item covers is reported. Need word → blocker; allergen
  name only → warning. Alternatives: a second LLM pass (excluded by the brief); food-only as
  blocker (rejected: food words appear in benign hotel email). Designed on dev: fires on exactly
  the same 5 emails as before (all "no allergies or special diets"), 0 new. Measured once on OOD:
  unchanged (1 email, ood-009, flagged before and after). Clean sets (offline): tasksource 2 of 60
  gain an R009 **warning** (no blocker): "rotten eggs" and the surname "Fischer" (German prefix
  `fisch*`); Enron 0 of 50. Not tuned on (external set); "Fischer" is logged as a known limit.
  The regenerated external report was **not** committed: an offline replay rewrites enron-032's
  live error ("context window full") as "no recorded answer" and reorders keys.
- 05:12 — **Category advisory, no migration.** `ops.request.category` is NOT NULL and a null
  model category was stored as `new_booking`. Decision: keep the schema (frozen), derive
  "missing" from the stored extraction (`missing_category()`), refuse validation until the
  reviewer chooses, record the choice as a correction. Alternative: a migration making the
  column nullable or adding `unknown` (moved to the schema-v6 proposal).
- 05:13 — `docs/proposals/schema-v6.md` written (category never null with `unknown`, previous
  dates for modifications, `normalized_class` from the model, evidence-first health items via an
  `evidence` key that sorts before `kind`); re-benchmark plan with criteria fixed in advance.
  Butter documented as a known limit in the model card. `tasks.ps1 drop-docker-cache` kept as
  an explicit task (README).
- 05:20 — Memory guard tripped on `test` (0.8 GB free, Docker VM 4.9 GB); waited 2 min, ran
  `drop-docker-cache`, retried after 45 s: passed (2.5 GB free). 1173 tests pass, 97 %.
- 05:21 — Progress: Package 0 done (commit next). **Package 1 plan:** the E2E browser runs
  against the Django live server in the pytest process, with the API in-process (the same
  wiring as the back-office tests) and the test PostgreSQL; not the full Compose core stack.
  Reason: the core stack plus Chromium does not fit the memory guard with Docker's VM at
  ~4.9 GB (it tripped with the test DB alone). Alternative: Compose core stack (rejected for
  memory; the CI job could use it later).
- 05:23 — Package 0 committed (8d2b541) and pushed. Note: the brief lists an "LLM cassette
  regression gate" among the existing CI gates; the workflow has none (the drift test of the
  demo requests now replays the qwen3 cassette in the unit tests).
- 05:25 — **Browser without download.** Playwright fetches browsers from its CDN, which is not
  in the allowed hosts. Decision: pin `playwright==1.62.0`, whose Chromium headless shell
  (revision 1234) is already in the local cache; CI uses the runner's preinstalled Chrome
  (`--browser-channel chrome`). Alternatives: `playwright install` (network rule), system Edge
  (not the headless shell the brief names).
- 05:27 — **Demo requests as a committed JSON in the API package** (the API image has no
  cassettes), generated from the cassette and guarded by a drift test. `body_text` is the
  composed source ("Subject:" line + body) so the quote offsets match; the future worker must
  store the same text (noted in the module).
- 05:31 — Scope vs brief, logged: the rules create **no baby-cot task** and a request has no
  confirmed stay, so F&B always sees the flag on requests (the 7-day window applies to dossiers).
  Covered instead on the seeded data: Housekeeping sees the seeded "install baby cot" task, F&B
  KOP sees its KOP task and not CRT's. No new business feature was invented for the tests.
- 05:33 — **E2E found a leak in my own screen**: R017's message (severity) shown to flag-only
  roles. Fixed in the API (health finding messages replaced for non-full views), tested.
- 05:40 — Mutation checks (R015 block, housekeeping masking, admin no-data): each test fails with
  the protection removed and passes once restored. 3 consecutive E2E runs: stable.
- 05:44 — axe-core added (`axe-playwright-python`, MIT, bundles axe-core 4.14.1 MPL-2.0):
  4 pages, no serious/critical violation; a removed label makes it fail (checked, restored).
- 05:48 — Progress: Package 1 done: full suite 1178 passed (97 %, core 98 %), `tasks.ps1 e2e`
  45 passed, test DB stopped. **Package 2 not started**: its brief is cut off mid-sentence
  ("all checks (no 5xx, schema-conformant responses, documented status codes),") and the
  remaining time (~1 h 45) is better spent on a clean finish than on half-built gates.
- 05:51 — CI on 0e3b246: `e2e` job **green**, `tests` job **red**: my opt-in guard ignored the
  e2e files but not the folder, so its conftest (Playwright import) loaded where Playwright is
  not installed. Fixed (`collect_ignore = ["e2e"]`), verified with Playwright imports forced to
  fail. Run report written.
- 06:00 — Package 2 started on the readable part of its brief: Schemathesis contract test
  (alternatives: wait for the full brief — no; build guesses at the cut-off gates — no).
  Schemathesis 4.36.5 (MIT; deps permissive, hypothesis MPL-2.0) in the dev group.
- 06:08 — Contract test green after documenting error responses (validation log #61); full
  suite 1179 passed (memory guard tripped once, 2 min + `drop-docker-cache`, retry passed).
- 06:14 — Disk: C: free 155 → 137 GB during the run. Cause: Docker Desktop's data disk
  (`docker_data.vhdx`, 26 GB, grows with test-DB runs and does not shrink by itself) and the
  WSL distro disk (8 GB). No download involved; far above the 25 GB stop line. Not compacted
  (system-level operation, owner's call).
- 06:17 — CI green on 6100a83 (all jobs). Test DB down, Docker Desktop stopped
  (`docker desktop stop`: quitting the window left its backend restarting WSL), `wsl --shutdown`,
  memory check OK. Run closed early (~1 h 15 before the limit): the rest of Package 2 is cut off
  in the brief, and guessing those gates would be the less conservative choice.

## Run 3 (2026-12-23 06:48 → 14:48 at the latest), brief `docs/autonomous-run-3.md`

- 06:48 — Brief read to its last line. The owner's message names `docs/briefs/autonomous-run-3.md`;
  the file is at `docs/autonomous-run-3.md`. Decision: use that file and commit it where it is
  (alternatives: move it to `docs/briefs/` — rejected, renaming the owner's file is not needed
  to execute it). Package order as in the brief; heavy steps through `tasks.ps1`.
- 06:55–07:01 — Package 0 built (canonical text, ADR 026, schema-v6 status). Local full suite
  on PostgreSQL **skipped after 3 memory-guard refusals** (1.2, 1.1, then 0.6 GB free once the
  test DB was up; Windows memory compression held ~3 GB, Chrome ~3.4 GB, neither mine to
  stop). Each retry followed the control (2 min wait, `drop-docker-cache`, then a clean
  `docker desktop stop` + `wsl --shutdown` + restart). Decision: commit with unit tests local
  (913 passed, core 98 %), and rely on the CI tests job (full suite on PostgreSQL) for the
  2 new DB tests, checked before Package 1 is pushed (alternative: stop the run until memory
  frees — rejected, the brief says skip and log). Docker and WSL stopped.
- 07:10 — Dependency review fails with "Forbidden": the repository's dependency graph is
  disabled (SBOM endpoint 404). Enabling it is a repository setting (hard limit). Decision:
  keep the job as a real required gate that fails until the owner enables it, listed as a
  blocking owner action in merge-readiness (alternatives: `continue-on-error` or removing the
  job — rejected, both would hide a gate).
- 07:12 — `workflow_dispatch` only works for workflows on the default branch, so "Deep gates"
  also runs on pushes to phase branches (code changes only) until it reaches `main`.
- 07:15 — No LICENSE file in the repository: the license policy assumes a permissive project
  license (strictest common case) and the choice is listed as an open owner question.
- 07:28 — Gate proofs (Package 1): Schemathesis blocks a temporary 500 on `GET /v1/camps`
  (ST101); pip-audit blocks `requests==2.19.1` (3 advisories); the permission matrix blocks a
  removed camp-level check on dossier detail (4 roles reach another camp). Finding: removing
  only the route's `require(DOSSIER_VIEW)` opened nothing, because `_load_visible` checks the
  same action per camp (defence in depth); the proof therefore removed the object-level check.
  All mutations reverted (`git diff` empty). The DB step passed on the 3rd memory-guard try.
- 07:32 — **Progress**: Package 0 done and pushed (c4c111c, CI green). Package 1: fast gates
  (CodeQL, dependency review, hadolint, licenses, OpenAPI contract, SHA pins) and deep gates
  (Trivy + SBOM green, performance smoke green, mutation testing being fixed in CI), rubrics,
  merge-ready, PR template, branch-protection doc, gate proofs. Package 2 starting.
- 07:44 — **Decision (P2, complexity)**: refactor the 8 blocks xenon ranked worse than C
  (3 runtime: rules `evaluate`, `enrich_item`, OpenAPI `breaking_changes`; 5 offline evaluation:
  `score_email` F, `summarise` F, `final_report` E, `summarise_negatives` E, `_attacks` E)
  instead of excluding the evaluation package. Alternatives: a scoped xenon exclusion (rejected:
  the brief's gate is "core and API", evaluation is core), raising the limit (forbidden).
  Behaviour check: offline replay of `bench`, `final`, `attacks`, `external` (dev + OOD and the
  local external cassettes, never the test split) before and after, 9 report files byte-identical
  (`diff -r`), plus the 58 evaluation tests and the rules/enrichment/OpenAPI suites.
- 07:44 — **Decision (P2, maintainability gates)**: one definition in `merge_ready.py`
  (`--only-maintainability`), run by a new CI job and by `tasks.ps1 merge-ready`: xenon (C max,
  core + API), radon MI (none below 10; lowest is `synthetic/emails.py` 13.4, the template
  bank), vulture at 60 % with framework decorators ignored and a reviewed whitelist, pylint
  duplicate-code at 6 lines (0 found; 8 was the first candidate, 6 is stricter and still clean),
  import-linter. The brief asked to *confirm* import-linter contracts run in CI: none existed;
  added two (core imports no service; API and back office independent). Vulture found two real
  dead items, removed rather than whitelisted: the back office's unused
  `api_client.dossier_health` (a health-data path no screen uses: data minimisation) and my own
  unused `READINESS` constant in `rubrics.py`.
- 08:05 — **Decision (P2, performance)**: the Locust load test runs the API as its own uvicorn
  process (the container's command) on the test PostgreSQL, not the Compose core stack.
  Alternatives: Compose core in CI (builds both images each night, holds ~3 GB of Docker VM
  locally). Same server and database; documented in performance-budget.md. Locust through
  `uvx` (no lock change). Local run: 50 users, 60 s, 2,673 requests, 0 failures, reads p95
  41-59 ms, writes 49-160 ms.
- 08:10 — **Decision (P2, SQL)**: EXPLAIN on a scaled throwaway database (25k requests, 7.5k
  dossiers, 15k tasks) showed the request list sorting the whole table (30.6 ms, growing per
  email). Migration 0004 adds indexes on `request.created_at` and `dossier.travel_start`
  (0.22 ms and 0.09 ms after). Tasks (4.2 ms with a camp bitmap scan) left as is.
- 08:15 — **Decision (P2, web gates)**: Lighthouse CI and ZAP run in a nightly `web` job
  through `infra/web/serve_stack.py` (real stack up, one command, always torn down). Not run
  locally: npm is outside the run's allowed network list and the ZAP image is large; their
  first result is the next CI run (deep gates also run on pushes to this branch). ZAP image
  pinned to 2.16.1. Medium/High ZAP alerts block unless accepted in writing with an expiry.
- 08:20 — **Decision (P2, reliability)**: the API now answers 503 + Retry-After on database
  outages (it gave a bare 500); only the exception type is logged (its text can hold SQL
  parameters). "Ollama down -> queued and retried" cannot be tested: no worker exists yet;
  tested what exists (visible failure, nothing invented, human review) and added an open risk.
- 08:25 — **Decision (P1 leftover, mutation)**: the CI mutation job had never run a mutant.
  Reproduced in a throwaway container of the project's own image (repo read-only, only PyPI),
  fixed by staging the core package as `./src`. Full run: 75.7 % (target 70), 40 import-time
  mutants accepted with a reason, 290 survivors listed as undecided: triage is a next step
  (not done in this run's time box).
- 08:30 — **Finding**: the full suite's contract test (Schemathesis) found a pre-existing 500:
  `latency_ms` above the 32-bit column. Bounded in the schema (422), OpenAPI regenerated,
  changelog note (not breaking: such values already failed).
- 08:33 — **Progress**: Package 2 complete locally (all checks green, 1,237 tests, core 98 %);
  committing and pushing. Next: P3 (MLflow, Trackio, HF publishing dry-runs).
- 08:37 — **Decision**: optional `tracking` dependency group (mlflow 3.19, trackio 0.47) so CI
  and the fast gates install nothing new. Alternatives: dev group (heavier CI), separate venv
  (two lock files). Reason: the brief asks for an optional group; tests use injected fakes.
- 08:40 — **Decision**: the JSON reports stay the source of truth; MLflow/Trackio stores are
  rebuilt from them (`tracking-sync`, idempotent) and gitignored. Alternative: log only from
  live bench runs (no backfill, store becomes a second truth). Reason: offline backfill without
  rerunning any model, never the test split (reports holding it are refused).
- 08:41 — **Finding/correction**: two committed reports are byte-identical; the first
  idempotence key (SHA + model) skipped one. Key now report path + SHA + model; store rebuilt.
- 08:42 — **Decision**: registry versions are model *configurations* (Ollama tag + prompt
  version, JSON artifact), not pyfunc models: Ollama holds the weights. `champion` = qwen3
  prompt `.6`; promotion of a `challenger` is documented as a human decision (ADR 027).
- 08:44 — **Decision**: publish commands read only the HF keys from an env file (`.env` by
  default, `--env-file` for tests), refuse even a dry run without the token, create private
  repos. Dataset excludes test split, hold-out (refused by path before opening), external and
  Enron. My dry-runs used a fake temp env file; the real `.env` was never read. No publish.
- 08:46 — **Finding**: MLflow 3.19 sends usage telemetry by default; disabled with env vars
  before import (network rule). Trackio storage redirected from the user profile into the repo.
- 08:48 — **Progress**: P3 complete locally (977 unit tests, core 98 %, mypy/ruff/maintainability
  green); committing and pushing. Next: CI check of 95632b8, then P4 (model comparison).
- 08:52 — **Finding (my regression)**: CI and Deep gates on 95632b8 failed: `/src/` in
  `.gitignore` made hatchling build empty wheels for the API and back office. Alternatives:
  keep the ignore and set `ignore-vcs` per package (touches 3 build configs), or stage
  mutmut elsewhere (mutmut needs a top-level `src/`). Decision: remove the line (CI-only copy
  on a throwaway runner), add a regression test, validation log #66.
- 08:53 — **Progress (hourly)**: P3 committed (1c1a3f3) and pushed; CI fix in progress. Next:
  confirm CI green, then P4.
- 08:54 — **P4 start.** Docker Desktop stopped, `wsl --shutdown`, test DB down before any
  model run. Licence check without downloading weights (Ollama registry manifest + licence
  blob): `nuextract` (3.8B, 2.18 GB) Apache-2.0; `qwen3:1.7b` Apache-2.0; `llama3.2:3b` Llama
  3.2 Community License. **Finding**: the Ollama `nuextract` template renders only user and
  assistant messages, so the frozen prompt `.6` system message is dropped; tested anyway
  under `.6` as the brief requires (no prompt change), expected to fail.
- 08:55 — **Decision (pre-registered before any candidate result)**: baseline = champion
  replayed offline on the same 10 dev emails (97.5 % fields, 100 % health and allergy
  recall). A candidate qualifies for full dev + OOD only if dev-smoke field accuracy AND
  health recall are both within 5 points of the baseline. Alternative: field accuracy only;
  rejected because allergies are health data and the critical metric. Champion unchanged
  whatever the result. Reports in `evaluation/reports/model-comparison/<model>/`.
- 09:01 — **qwen3:1.7b smoke**: 83.8 % fields (−13.7 points), health and allergy recall
  100 %, 0 invalid JSON, p50 4.6 s / p95 7.9 s, 1.47 GB VRAM. Does not qualify (field gap
  > 5 points). **Blocked**: `ollama rm` is denied by the settings deny list; not worked
  around (no API delete). Non-qualifying models downloaded in this run are left for the
  owner to remove (listed in the run report).
- 09:07 — **llama3.2:3b smoke**: 78.8 % fields (−18.7 points), health and allergy recall
  100 %, 10 % invalid JSON, p50 5.0 s / p95 7.9 s, 2.32 GB VRAM. Does not qualify.
- 09:23 — **NuExtract smoke**: guard tripped twice at model load (exit 3; free RAM < 2 GB);
  after the 2-minute waits (WSL already down) the third attempt completed: 35 % fields, 0 %
  health recall, 90 % invalid JSON, 74 % on GPU, p50 38 s. Does not qualify.
- 09:24 — **Decision**: no candidate within 5 points: no full dev + OOD run, no challenger
  registered, champion unchanged. Cassettes and smoke reports committed as evidence;
  `evaluation/reports/model-comparison/README.md`, model card section. Models left installed
  for the owner (removal blocked): qwen3:1.7b, llama3.2:3b, nuextract:latest.
- 09:25 — **Finding (Deep gates on 9465e72)**: mutation now runs and passes; two real issues:
  (1) the 50-user load test hit a 500: concurrent `PUT /v1/purchasing/lead-times` race on
  `uq_diet_lead_time_camp_id` (select-then-insert); (2) Lighthouse's login script failed on
  the second URL. CI (fast gates) green on 9465e72 except dependency review (known: graph
  disabled).
- 09:31 — **Guard x3 (test-db)**: 09:27 (1.3 GB free, Docker starting), 09:29 (0.5 GB,
  vmmemWSL 4.8 GB, after a 2-minute wait), 09:30 (1.4 GB, after `drop-docker-cache`). Per the
  controls: local test-DB step skipped; Docker stopped and WSL shut down (6.2 GB free).
  Decision: verify the lead-time race fix in CI, which runs PostgreSQL 16: first a commit
  with the regression test only (to see CI catch the race), then the fix. Alternative: close
  Chrome/VS Code to free RAM: refused, not my processes.
- 09:37 — **Proof**: CI on the test-only commit 92d438e: the new concurrency test fails
  (several of 12 writers get 500), 1,255 other tests pass. Committing the atomic upsert and
  the Lighthouse login fix; then re-running CI and Deep gates.
- 09:38 — **Finding (self-review)**: re-reading the P3 brief showed my first version covered
  it only in part (runs per report, few params, no external sets, no intervals, no
  aggregates in the dataset, no MLflow-generated table). Decision: complete it now rather
  than report a gap; mapping moved to `tracking_runs.py` (pure), store rebuilt from reports.
- 09:46 — **CI on de94366**: CI green (except dependency review, known); Deep gates: lead-time
  fix confirmed (load test green), Lighthouse green, mutation green, Trivy green; ZAP did not
  run: `serve_stack` used `str.format` on the shell script (KeyError). Fixed (placeholders
  only) with a test.
- 09:48 — **Progress (hourly)**: P3 complete against the brief, P4 done, deep-gate fixes in.
  Next: push, re-run Deep gates, then P5 screenshots.
- 10:02 — **P5 MLflow capture**: `evaluation/tools/mlflow_screenshot.py` (local server, compare view of
  the 4 screened dev runs, server tree stopped with `taskkill /T`). Alternative: the in-app MLflow
  page by hand — not reproducible. No listener left on 5000 (checked).
- 10:03 — **P5 core stack**: the brief says "start only the core stack"; the E2E suite runs the API
  in-process on the Django live server and needs only the test PostgreSQL, so I started that (lighter
  than `core`). Docker Desktop started for it (it had been stopped at 09:31).
- 10:06 — **P5 screens**: two capture tests added (validation, R015 cleared, task held until the guest
  confirms, Finance 403) reusing the role tests' flows. E2E 47/47.
- 10:08 — **Found by the screenshots**: list shows `2026-12-2309:04` and tab `Needsreview`. Fixed with
  a test written first. Memory guard tripped once on `test-db` (1.2 GB free): cache dropped, waited
  2 min, retry passed.
- 10:13 — **Found by the full local suite (contract fuzzer)**: NUL camp code on `POST /v1/dossiers`
  -> PostgreSQL DataError -> 500. Pre-existing. Fixed with a `/v1` router dependency (422, value never
  echoed); alternatives: a validator on each schema (misses query strings and future routes) or a
  middleware (would need its own error format). Tests first (red, then green).
- 10:17 — Full suite on the test DB: 1284 passed, 0 skipped; mypy strict 108 files; ruff clean.
- 10:21 — E2E re-run for the corrected list screenshot: 47/47.
- 10:23 — **Docker disk report**: `docker system df` before = after (images 12.63 GB, build cache
  657.8 MB). Project label is `safariops` (images built before the rename). Pruned dangling images
  of `safariops`, `holidayops`, `holidayops-test` only: 0 B reclaimed (none dangling; the two project
  images are used by the stopped core containers). Build cache not pruned: its records carry no
  Compose label, so I cannot prove it is this project's (hard limit). Docker stopped, `wsl --shutdown`.
- 10:26 — Pushed bf8be7e (P5 screens) and 6d5d3c5 (NUL fix). CI on 5de349a: fast gates green except
  Dependency review (known open risk). Deep gates: ZAP now runs and the gate FAILS on 2 real Medium
  findings on the back office (no CSP; WhiteNoise `Access-Control-Allow-Origin: *`). Decision: fix
  both in code; alternative (written acceptance in zap-accepted.toml) rejected: both are cheap and
  real, and accepting would weaken the gate's purpose.
- 10:29 — CSP middleware + `WHITENOISE_ALLOW_ALL_ORIGINS = False`; tests first, seen red with the
  change stashed; new E2E test (htmx button under the CSP, no console violation).
- 10:30–10:33 — Memory guard on E2E tripped 3 times (0.5 / 1.8 / 0.5 GB free) after test DB down,
  cache drop + 2 min wait, and `wsl --shutdown` + fresh Docker. Skipped locally per the controls;
  verified in CI instead. Docker stopped, WSL shut down.
- 10:36 — **Progress (hourly)**: P5 done (5 new screens, 3 defects found and fixed: list labels, NUL
  500, ZAP CSP/CORS). bc5a44c pushed, CI and Deep gates running. Next: CI result, merge-ready,
  run report, PR checklist, end-of-run shutdown.
- 10:40 — CI on bc5a44c: CI green except Dependency review (known); **Deep gates green, ZAP
  included** (the CSP/CORS fix works). E2E green in CI with the new htmx-under-CSP test.
  `tasks.ps1 merge-ready`: NOT READY, single blocking item: Dependency review (owner setting).
- 10:42 — Run report written (run 3 section prepended; earlier reports kept). Draft PR #2 body
  updated: items ticked only where verified in the repository; external negatives under `.6`
  left open (the reports do not record the prompt version).
- 10:43 — **End of run.** Checked: `ollama ps` empty; Docker Desktop stopped; WSL distributions all
  Stopped (no vmmemWSL); no listener on 5000/7860/55432; no MLflow/Trackio/uvicorn process.
  Final memory reading: 5.8 GB free of 15.8 GB, commit 17.4 of 59.5 GB (29 %), C: 125.6 GB free.
  The owner's `evaluation/review_sheet_coomment.csv` was never touched.
