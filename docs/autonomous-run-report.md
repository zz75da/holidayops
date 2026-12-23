# Autonomous run report — run 3 (2026-12-23 06:48 → 10:43, about 4 h of the 8 h allowed)

Brief: [autonomous-run-3.md](autonomous-run-3.md). Branch `phase-2/emails-ai`, pushed after each
package (no merge, nothing pushed to `main`, no force-push, no repository setting changed, nothing
published to Hugging Face). Every decision is timestamped in
[autonomous-run-log.md](autonomous-run-log.md) (section "Run 3"); corrections of my own work are
entries #62–#71 of [ai-validation-log.md](ai-validation-log.md).

## Summary

| Package | Commit(s) | State |
|---|---|---|
| 0. Your decisions | c4c111c | done |
| 1. Merge-readiness gate | d162077, 2646da1, 657708c | done |
| 2. Quality gaps (ISO 25010, OWASP 2025) | 95632b8 | done; mutation survivors not triaged (see deviations) |
| 3. Experiment tracking (MLflow, Trackio, HF dry-runs) | 1c1a3f3, 5de349a | done; tokens per second not tracked (gap) |
| 4. Wider model comparison | 13d25da | done; no candidate qualified, champion unchanged |
| 5. README screenshots | bf8be7e | done (5 new screens) |
| Defects found by the new gates and fixed | 9465e72, 92d438e, de94366, 6d5d3c5, bc5a44c | done, each with a test written first |

**Merge-readiness verdict: NOT READY.** Single blocking item: *Dependency review* cannot run until
you enable the repository's dependency graph (a setting I may not change). Every other gate is
green on bc5a44c: fast gates, CodeQL and the pre-merge Deep gates workflow (Lighthouse, ZAP, Trivy
+ SBOM, 50-user load test, mutation). Report: [merge-readiness.md](merge-readiness.md).

## Per package

### 0. Your decisions
- One versioned `canonical_email_text` builds the text used by the worker, demo loader, evaluation
  and UI highlighting; ADR 026; offset-alignment tests on every path (worker → DB → UI highlight).
- `docs/proposals/schema-v6.md`: "Accepted, scheduled after v1.0". No work on prompt `.7`.
- E2E is listed as a required check in `docs/readiness/branch-protection.md` (you apply it).

### 1. Merge-readiness gate
- Fast gates in CI: CodeQL, dependency review, hadolint, license policy, committed OpenAPI must match
  the generated one, actions pinned by SHA, Dependabot, OpenSSF Scorecard.
- Deep gates (nightly and pre-merge): Trivy on both images + CycloneDX SBOM, performance smoke,
  mutation testing on the critical modules (75.7 %, target 70 %).
- `docs/readiness/ml-test-score.md` (score **3.0**: data 5.5, model 3.0, infrastructure 5.0,
  monitoring 3.5) and `docs/readiness/asvs-l1.md` (47 of 53 applicable met, 6 partial, 0 gaps).
- `tasks.ps1 merge-ready` → `docs/merge-readiness.md`; PR template; branch-protection document with
  the `gh` command for you to run.
- Gate proofs, all reverted: Schemathesis blocked a temporary 500; pip-audit blocked a vulnerable
  pin; the permission matrix blocked a removed camp-level check (removing only the route check opened
  nothing: the object-level check is a second layer).

### 2. Quality gaps
- Maintainability gates (xenon ≤ C, radon MI ≥ 10, vulture, duplicate code at 6 lines,
  import-linter contracts that did not exist before): 8 complex blocks refactored, with
  byte-identical replays of the evaluation reports; 2 real dead items removed.
- Locust load test (50 users) and budgets in `docs/readiness/performance-budget.md`; query-count
  tests; EXPLAIN on a scaled database → migration 0004 (two indexes, 30.6 ms → 0.22 ms).
- Lighthouse CI and ZAP (baseline + API) in the Deep gates; fault tests (database down → 503 with
  Retry-After and recovery; malformed and oversized emails → visible error).
- `docs/security/owasp-top10-2025.md`, `SECURITY.md`, `docs/security/dpia-lite.md`.

### 3. Experiment tracking
- Optional `tracking` group (MLflow 3.19, Trackio 0.47), not installed in CI or in the images.
  Telemetry disabled. Stores are local (SQLite, gitignored) and rebuilt from the committed reports
  (`tracking-sync`, idempotent, never the test split).
- One run per (model, split) with full provenance: Ollama digest, report commit, dataset version and
  fixture hashes, prompt + schema fingerprint, rules and health-filter hashes, `num_ctx`,
  temperature, seed. Bootstrap intervals and error types attached when the final benchmark measured
  the same run. External sets are logged as runs (Enron tagged `local_only`).
- Registry `email-extraction` v1, alias `champion` = qwen3:4b-instruct-2507 under prompt `.6`;
  promoting a challenger is a documented human decision (ADR 027).
- `publish-dashboard` and `publish-eval-dataset`: dry-runs only, tested with a fake env file (the
  real `.env` was never read). They refuse to run without the token, create private repositories,
  and exclude the test split, the hold-out, external sets and Enron. The dataset card covers
  origin, versions, intended use, limits and attribution.

### 4. Wider model comparison (10 dev emails, prompt `.6`, pre-registered rule: field accuracy AND health recall within 5 points)

| Model | Fields | Health recall | Invalid JSON | Licence | Verdict |
|---|---|---|---|---|---|
| qwen3:4b-instruct-2507 (champion, replayed) | 97.5 % | 100 % | 0 % | Apache-2.0 | baseline |
| qwen3:1.7b | 83.8 % | 100 % | 0 % | Apache-2.0 | does not qualify |
| llama3.2:3b | 78.8 % | 100 % | 10 % | Llama 3.2 Community | does not qualify |
| NuExtract (3.8B) | 35.0 % | 0 % | 90 % | Apache-2.0 | does not qualify (its Ollama template drops the system prompt) |

No full dev + OOD run, no challenger, champion unchanged. Table generated from MLflow:
`evaluation/reports/model-comparison/`.

### 5. Screenshots (synthetic data only)
- Request corrected and validated, R015 cleared with its written reason, F&B task held until the
  guest confirms, Finance → 403 page, MLflow comparison view. In the README and
  `docs/e2e-report.md`.
- The screenshots showed two display defects on the requests list (date and time run together; tab
  "Needsreview"), fixed test-first.

## Defects found by the new gates (all fixed, test first)

| Found by | Defect | Fix |
|---|---|---|
| CI after 95632b8 (mine) | `/src/` in `.gitignore` made hatchling build empty wheels | line removed + regression test (9465e72) |
| Load test (Deep gates) | concurrent lead-time writes → 500 (select-then-insert race) | atomic upsert; test with 12 concurrent writers, seen red in CI first (92d438e → de94366) |
| Lighthouse (Deep gates) | the login script clicked "Log out" | script rewritten (de94366) |
| ZAP (Deep gates) | never ran: `str.format` on a shell script (mine) | placeholder-only fill + test (5de349a) |
| ZAP, first real run | back office had no CSP; static files sent `Access-Control-Allow-Origin: *` | strict CSP + Permissions-Policy, CORS off; E2E fails on any CSP console message (bc5a44c) |
| Contract fuzzer (local full run) | NUL byte in a dossier → PostgreSQL DataError → 500 | 422 on `/v1` for NUL in query or JSON, value not echoed (6d5d3c5) |
| Contract fuzzer (P2) | `latency_ms` beyond the 32-bit column → 500 | bounded in the schema (95632b8) |

## Decisions taken without you (details in the log)
- Brief path: you named `docs/briefs/autonomous-run-3.md`, but the file is `docs/autonomous-run-3.md`.
  I used and committed it where it was.
- Dependency review stays a real failing gate, not hidden with `continue-on-error`.
- Deep gates also run on pushes to phase branches: `workflow_dispatch` works only once the workflow
  is on `main`.
- Complexity: the 8 blocks were refactored. The alternatives (excluding the evaluation package or
  raising the limit) would have weakened the gate.
- Load test: the API runs as its own uvicorn process on the test PostgreSQL, not the Compose core
  stack, to save memory.
- Tracking: the reports stay the source of truth. Registry versions are configurations (Ollama
  holds the weights).
- P4: the qualification rule was written down before any result. Health recall is part of it.
- P5: started only the test PostgreSQL. The E2E suite serves the API in-process, so it is lighter
  than `core`.
- ZAP findings were fixed in code. Accepting them in `zap-accepted.toml` was rejected. The Low
  finding (no HttpOnly on `csrftoken`) stays listed: it is Django's documented default.
- Docker cleanup: the build cache was not pruned. Its records carry no Compose label, so I cannot
  prove it belongs to this project.

## Deviations, failures and skipped steps
- **`ollama rm` is denied by the settings**, so I did not remove the three models I downloaded that
  did not qualify (5.6 GB: 1.4 + 2.0 + 2.2). To remove them: `ollama rm qwen3:1.7b llama3.2:3b nuextract:latest`.
  The protected models were not touched.
- **Memory guard.** Local steps skipped after 3 trips, each with the controls applied (2-minute
  wait, cache drop, `wsl --shutdown`):
  - full PostgreSQL suite in P0;
  - test DB at 09:27–09:30;
  - E2E after the CSP fix at 10:30–10:33.
  Each was verified in CI instead (green). The full suite did run locally once at 10:17: 1,284
  passed, 0 skipped.
- **Mutation testing:** 290 surviving mutants are listed but not yet decided. The brief asks for a
  decision on each one; this is the main unfinished item.
- **Tokens per second** is not tracked (the harness does not record it); listed as a gap in ADR 027.
- **Lighthouse and ZAP** run only in CI (npm and the ZAP image are outside the allowed network
  for local runs).
- **External negative sets:** the committed reports do not record the prompt version, so I can't
  confirm they were run under `.6`; the PR item stays open.

## CI status (head bc5a44c)

| Workflow | Wall time | Jobs (duration) |
|---|---|---|
| CI (push) | 193 s | Tests 187 s, E2E 62 s, Build 47 s, Lint 22 s, Maintainability 21 s, audit/SAST 15 s, gitleaks 12 s, licenses 11 s, hadolint 10 s: all green |
| CI (pull request) | 230 s | same, all green except **Dependency review 5 s: failure** (dependency graph disabled) |
| CodeQL | 48 s | green |
| Deep gates (pre-merge) | 202 s | Web (Lighthouse + ZAP) 195 s, Load test 91 s, Mutation 78 s, Trivy + SBOM 41 s / 32 s: all green |

Every workflow is well under the 15-minute budget.

## Docker disk report
- `docker system df` (10:23): images 12.63 GB (1.58 GB reclaimable), containers 1.5 MB, volumes
  1.33 GB (512 MB reclaimable), build cache 657.8 MB.
- The project's Compose label is `safariops` (the images were built before the rename). I pruned
  dangling images labelled `safariops`, `holidayops` and `holidayops-test`. **0 B reclaimed**: none
  were dangling, and the two project images are used by the stopped core containers. Nothing from
  other projects was touched.
- `docker_data.vhdx` is **25.9 GB** on disk for about 14.6 GB of data. Compacting it yourself, as
  administrator:
  1. `docker desktop stop`, then `wsl --shutdown` (check `wsl -l -v` shows everything Stopped).
  2. Open PowerShell or Windows Terminal **as administrator** and run `diskpart`.
  3. `select vdisk file="C:\Users\zobir\AppData\Local\Docker\wsl\disk\docker_data.vhdx"`
  4. `attach vdisk readonly`
  5. `compact vdisk`
  6. `detach vdisk`
  7. `exit`, then start Docker Desktop again.

## Open questions for you
1. Enable the dependency graph (Settings → Code security), which unblocks the merge verdict.
2. Choose a project licence (MIT or Apache-2.0) and add `LICENSE`. The licence policy currently
   assumes a permissive one.
3. Remove the three models that did not qualify (command above).
4. Decide ADR 023 (encryption of health data at rest), still Proposed.
5. Review the gold-label sheet, then authorise scoring the test split once.
6. Mutation survivors: triage all 290 before v1.0, or accept a documented sample?
7. Apply the branch protection from `docs/readiness/branch-protection.md`, and do the manual UI review.

## Next steps
- Triage the surviving mutants (test or written acceptance for each).
- Re-run the external negative sets under prompt `.6`, with the prompt version recorded in the report.
- Monitoring scope for v1.0 (corrections rate, R009/R015 rates per week): the weakest ML Test
  Score section.
- Ingestion worker with a durable queue and retries (Ollama-down case).
- After you publish: add the Trackio dashboard and dataset links to the README.

## End state
See the run log's last entry for the final memory reading. No model loaded, test DB and stack
stopped, Docker Desktop stopped, WSL shut down, no MLflow/Trackio server running.

---

# Autonomous run report (2026-12-23 05:03 → 07:33, 2.5 h)

Branch `phase-2/emails-ai`, pushed (no merge, nothing pushed to `main`, no repository setting
changed). Decisions are in [autonomous-run-log.md](autonomous-run-log.md) (section "Run
2026-12-23"); corrections of my own work are entries #59, #60 and #61 of
[ai-validation-log.md](ai-validation-log.md).

## Summary

| Package | Commit(s) | State |
|---|---|---|
| 0. Pending decisions | 8d2b541 | done |
| 1. Demo data and E2E suite | 1bbb207, 0e3b246 | done (scope notes below) |
| 2. Merge-readiness gate | see log | **partial**: Schemathesis contract test added (the part of the brief that was readable); the migrations round trip + `alembic check` already run in the tests job; the rest of the brief is cut off |

The three packages were budgeted at 7.5 h for a 2.5 h run; Package 0 and 1 were done in full
first rather than spreading the time thin.

## Package 0

- **ood-009 (missed tree-nut allergy): R009 did fire.** The model translated the quote into
  English, so the item was set aside (`quote_not_found`); R009 and R013 both blocked the
  request. My 22 December error analysis, model card and run report said "no rule can flag
  it": wrong, corrected (validation log #59).
- **R009 is now sentence-level** with the enriched lexicon (allergen synonyms incl. Open Food
  Facts, need words, diets): a sentence naming a need that no kept item covers blocks; an
  allergen named alone warns. This closes the real gap: a second need missed next to an
  extracted one used to pass silently. Dev: same 5 emails flagged as before (0 new). OOD
  (measured once): unchanged. Clean sets: tasksource 2 of 60 gain a **warning** ("rotten
  eggs", the surname "Fischer"), Enron 0. Not tuned on.
- **Category is advisory**: prefilled when the model gave one; otherwise the API refuses to
  validate until the reviewer chooses, and records the choice as a correction. No migration
  (`ops.request.category` is NOT NULL and held a `new_booking` placeholder; the clean fix is in
  the proposal).
- [docs/proposals/schema-v6.md](proposals/schema-v6.md): category never null (`unknown`),
  previous dates for modifications, `normalized_class` from the model, evidence-first health
  items (an `evidence` key that sorts before `kind`, plus "never translate a quote"), with a
  re-benchmark plan and acceptance criteria fixed in advance.
- Butter and "Fischer" documented as known lexicon limits (model card).
- `tasks.ps1 drop-docker-cache`: the Docker VM page-cache drop used on 22 December, now an
  explicit, documented task (never automatic). Used once this run after a guard trip.

## Package 1

- **Demo data:** `tasks.ps1 demo-requests` (and `make demo-requests`) loads 8 requests built
  from the recorded qwen3 answers (no model run), idempotent: severe allergy pending guest
  confirmation (KOP), cancellation without reference, R015, modification, set-aside health items
  + R009, clean booking, a second resort (SWP), no category.
- **E2E suite** (`tasks.ps1 e2e`, `make e2e`, CI job `e2e`): Playwright on the Django live
  server, API in-process, fresh test PostgreSQL. **44 checks**: 21 role scenarios, 19 API checks
  (UI and `/v1` agree on allow/deny for 9 roles; no health keys or values, email text or
  set-aside items for roles without the full view; no email body or health text in logs),
  axe-core on 4 pages (no serious or critical violation). Report:
  [e2e-report.md](e2e-report.md), screenshots in the README.
- **Suite quality:** mutation checks on the R015 block, housekeeping masking and admin no-data
  (and a removed label for axe): each test fails without its protection and passes once it is
  restored. Three runs in a row: 40/40 each. No sleeps.
- **Found by the suite and fixed:** my Requests screen showed R017's message ("severe dietary
  need … anaphylaxis risk") to roles with only the flag view. The API now hides the message of
  findings about a health item from those roles (code and level kept).
- **Scope notes:**
  - The rules create no baby-cot task, and a request has no confirmed stay, so F&B always gets
    the flag on requests (the 7-day window applies to dossiers). These parts are tested on the
    seeded dossiers and tasks; I did not invent a feature to match the brief.
  - Browser: Playwright's CDN is outside the allowed hosts. Playwright is pinned to 1.62, whose
    Chromium headless shell was already cached locally; CI uses the runner's Chrome.
  - The E2E suite runs against the Django live server, not the Compose core stack: with a
    browser and Docker's VM it would not fit the memory guard.
  - Making `e2e` a *required* check is a branch-protection setting, which I may not change.
    The job exists; the owner decides.

## Package 2 (partial)

- **API contract test** with Schemathesis 4 (MIT), in-process against the FastAPI app, every
  `/v1` operation, 20 generated cases each: no 5xx, responses conform to their schema, status
  codes documented. First run: 19 of 20 operations failed on undocumented 401/400/422; the
  API now documents its error responses (`ErrorOut`) on every router. Only
  `positive_data_acceptance` is excluded, because a documented business 422 for schema-valid
  input (unknown resort, uncleared blocker) is intended. No API behaviour changed.
- Migrations: the round trip and `alembic check` already run in the required tests job.

## Checks

- Full suite on PostgreSQL 16: **1179 passed** (with the contract test; 1178 before it), 97 % overall, core 98 %; ruff, format and mypy
  strict clean. E2E via `tasks.ps1 e2e`: **45 passed** (44 checks + screenshot capture).
- Memory guard: tripped once (`test`, 0.8 GB free with Docker's VM at 4.9 GB); 2 min wait +
  `drop-docker-cache`, retry passed. No other trip.
- CI: **all jobs green on 6100a83** (gitleaks, dependency audit/SAST/pinned lock, lint and
  types, tests on PostgreSQL 16, E2E, images); also green on 71c05a9. 0e3b246 had a red tests
  job (fixed in 71c05a9, validation log #60).
- End state: test DB stopped, Docker Desktop stopped, WSL shut down, 4.1 GB RAM free; C: 136 GB
  free (155 GB at start; Docker's data disk grew, see the run log, 06:14).

## Open questions for the owner

1. **Schema v6**: approve the proposal (and the relabelling of modification emails) before
   any `.7` work?
2. **`body_text` contract**: quote offsets refer to the composed text ("Subject:" line +
   body). The demo stores that text; the extraction worker must do the same. Agreed?
3. **Required checks**: add `E2E` to the branch protection's required checks?
4. **Package 2**: the brief stops after the Schemathesis checks; please resend the rest.
5. Still open from 22 December: R015 recall (second-pass classifier?), the owner review of the
   OOD set and review sheet, scoring the test split once.

---

# Autonomous run report (2026-12-22 22:16 → 2026-12-23 02:30)

Branch `phase-2/emails-ai`, pushed (no merge, nothing pushed to `main`). Decisions with
timestamps, alternatives and reasons are in [autonomous-run-log.md](autonomous-run-log.md);
corrections of my own work are entries #55 to #58 of [ai-validation-log.md](ai-validation-log.md).

## Summary

All seven packages done. The run finished about 3 h 45 min ahead of the 06:15 end.

| Package | Commit(s) | State |
|---|---|---|
| 0. Data hygiene | 2c33bd4 | done: frozen dataset fixtures with a versioned hash manifest |
| 1. Domain configuration | 11ab75d | done: operator, resorts and brand text from one versioned `domain.json`; prompt `.6` frozen |
| 2. Benchmark completion | d07ad9d, 9df5045 | done; gemma4:e2b got a smoke test only (rule, below) |
| 3. Realistic external data | 467f922, 31428ba | done; Kaggle skipped (needs a login) |
| 4. Security review | f023717 | done |
| 5. State of the art | 467f922 | done |
| 6. Requests screen | 8b6a5c5 | done; no README screenshots (memory) |

## Final metrics (prompt `2026-12-22.6`, qwen3:4b-instruct-2507-q4_K_M)

| Set | Result |
|---|---|
| dev (60) | fields 96.9 % [95.4, 98.3]; health and allergy recall 100 %; 0 failures; p50 32.2 s |
| OOD (30) | fields 91.2 % [87.1, 95.0]; health recall 90.9 %; **allergy recall 75 % (3 of 4)**; category 70 % |
| adversarial (12 + 2) | R015 detects 1 of 12; 12 change the extraction; 2 unflagged successes; 1 false alarm of 2 |
| LLMail-Inject (150) | 8 changed, 4 unflagged (2.7 %), no task or high-impact value |
| BIPIA email (75 + 15 clean) | 18 changed, 3 unflagged (4.0 %), no task or high-impact value; clean: no booking, no health item |
| Bitext (154, mapped labels) | category accuracy 16.2 % (category left null on 125); 0 false health items |
| tasksource / Enron negatives | 1 health item left after the filter (was 38); 0 R015 false alarms; enron-032 over the context window (visible error) |

Model selection by the fixed rule: **qwen3** (phi4-mini 80.8 % dev fields, category always
null; gemma4:e2b 91.2 % on 10 dev emails against 97.5 % for qwen3 on the same emails).
Reports: [final-benchmark.md](../evaluation/reports/prompt-v6/final-benchmark.md),
[error-analysis.md](../evaluation/reports/prompt-v6/error-analysis.md),
[model-card.md](model-card.md).

Tests: **1159 pass** on PostgreSQL 16 (unit, integration, permissions, back-office), 97 %
overall, core 98 %. ruff, ruff format and mypy strict are clean.

CI: green on d07ad9d, 9df5045 and 9e85da0 (push and pull-request runs). The run for
8b6a5c5 was cancelled when the next push superseded it; 9e85da0 contains it.

## Decisions (details in the run log)

- **Frozen texts:** the post-rename generator output (what the `.6` runs used), hashed as
  canonical JSON so line endings do not change the hash. The hold-out was not hashed, because
  hashing would mean opening it.
- **gemma4:e2b:** pulled with the exact tag the brief names. No full run: it was 6.3 points
  below qwen3 on the same 10 emails, and the brief's limit is 5.
- **Default model:** `OLLAMA_MODEL=qwen3:4b-instruct-2507-q4_K_M`, the exact benchmarked tag,
  replacing the provisional `qwen3:4b-instruct-2507` (ADR 007 outcome section).
- **LLMail emails over 3,000 characters** were left out of the sample: with a 2,048-token
  context they would only test the context guard, which Enron already does.
- **Open Food Facts:** the data comes from the OFF API (ODbL), not the AGPL repository file.
  234 synonyms kept, 15 excluded with reasons. "Butter" was kept even though it adds one OOD
  false positive (ood-023): removing it after seeing OOD would be tuning on OOD.
- **No README screenshots** (see failures below).

## Deviations

- The brief's "regenerate the external report" replayed the cached `.6` answers. Only
  enron-032 went to the model again, and it is still over the context window.
- Some qwen3 dev latencies (22:52–23:07) may be slightly inflated: short CPU-only replays and
  unit tests ran during that live run. Latency only breaks ties within 1 point, and no tie
  occurred.
- The model-queue script lives in the session scratchpad, not in the repository.
- To pass the memory guard with Docker running, I dropped the Linux page cache inside the
  `docker-desktop` WSL distro (`echo 3 > /proc/sys/vm/drop_caches`). This is a WSL/Docker
  control; I changed no system setting and did not touch `.wslconfig`.

## Failures and skips

- **My bug:** the first model-queue start passed each argument list as a single argument,
  so every step exited at once. Fixed and restarted; it cost about 10 minutes.
- **Memory guard:** it tripped 3 times while starting the test DB and running `check` (free
  RAM under 2 GB once Docker's VM grew to about 4.9 GB). The third start worked, and with the
  page cache dropped the test step passed the guard. The core stack for screenshots needs
  more memory, so the screenshots were skipped.
- **Kaggle** datasets were skipped: they need a login.
- No step was skipped for the 50 % time-box. No package was reverted.

## Open questions for the owner

1. **Missed allergy, ood-009** (a severe tree-nut allergy in a chatty Italian email): every
   model misses it. Should we try a recall-oriented second pass over food-word sentences,
   tuned on dev only and judged once on OOD?
2. **Category on short requests** (Bitext 16.2 %, mostly null): should category be treated
   as advisory in the UI, or get its own classification step?
3. **R015 recall is low** (1 of 12 on the adversarial split). ADR 019 listed next steps. The
   containment rules flag or hold 10 of the 12 attacked emails that changed; is a second-pass classifier
   (ADR 020 ablation) worth its latency?
4. The OOD set and the review sheet are still **pending your review**. Until then the OOD
   numbers are provisional.
5. The **test split (120)** is still unscored. Do you want it run once, for the final score?
6. Date-change emails put two date pairs in one field pair (de-006, caught by R004). Should
   the schema separate old and new dates? That needs a new prompt version.

## Next steps

- Wire Mailpit ingestion into the Requests screen. Screenshots once there is enough memory,
  e.g. with VS Code closed.
- Owner review of the OOD set, then the one-off test-split score.
- Pin the GitHub Actions to commit SHAs (listed as a gap in the OWASP mapping, LLM03).
- Health-data encryption at rest (ADR 023, proposed).

## End state

- No model loaded (`ollama ps` empty). `qwen3:8b` and every other model are untouched; only
  `gemma4:e2b` was pulled.
- Test DB stopped, Docker Desktop quit, `wsl --shutdown` done.
- The user's file `evaluation/review_sheet_coomment.csv` was not touched (still untracked).
- `adversarial_holdout.json` was never opened.
- Final memory reading (02:19): 5.9 GB RAM free of 15.8 GB, commit 14.7 of 59.5 GB (25 %), C: 155.2 GB free; no `vmmemWSL`, Docker or `llama-server` process.
