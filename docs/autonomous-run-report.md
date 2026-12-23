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
