# Threat model

Scope: the HolidayOps platform as built in phases 1 and 2 (API, back-office, extraction
pipeline, local LLM, evaluation tooling). It runs locally (Docker Desktop + native Ollama) on
synthetic data; the model below is written as if it were deployed for a real operator, and
each gap says what a production deployment would still need.

Related: [OWASP Top 10:2025 mapping](owasp-top10-2025.md), [DPIA-lite](dpia-lite.md),
[OWASP Top 10 for LLM applications mapping](owasp-llm-top10.md),
[OWASP ASVS 5.0 Level 1](../readiness/asvs-l1.md), [ML Test Score](../readiness/ml-test-score.md),
[security policy](../../SECURITY.md),
[permission matrix](../permissions.md), ADRs 003, 005, 006, 016, 017, 019, 020, 022, 023, 025.

## Assets

| Asset | Why it matters | Where it lives |
|---|---|---|
| Guest health and diet data (allergies, intolerances, mobility, halal/kosher needs) | Special-category data (GDPR art. 9); a wrong or lost allergy can hurt a guest | `ops.request_health`, `ops.traveller_health`, `ops.service_task_health` (clear text today; column encryption proposed in ADR 023, not implemented) |
| Bookings and dossiers | Business record; wrong changes cost money and trust | `ops.dossier`, segments, travellers |
| Inbound email bodies | Personal data, may contain health data and injected instructions | `ops.inbound_email` (API), never in logs |
| Credentials: JWT private key, service API keys, DB role passwords, Zoho refresh token | Full access to data or actions | `secrets/` and `.env` (gitignored, never printed), hashed API keys in DB |
| Audit trail | Proof of who read health data and who validated what | `ops.audit_event` |
| Extraction prompt, rules and evaluation sets | Integrity of the AI pipeline; tuning on test data would fake the metrics | repository (fixtures under a hash manifest) |

## Actors

- **Guest or travel agent** (outsider): writes the emails. May be careless, or hostile
  (prompt injection, false allergy, fake reference).
- **Staff roles**: reservations, F&B per camp, camp manager, finance, purchasing, admin
  (docs/permissions.md). The admin has no automatic access to health data.
- **Extraction worker**: service account with one scope (create requests).
- **Developer / CI**: dependencies, models, datasets.

## Trust boundaries and data flow

```mermaid
flowchart LR
  E["Email (untrusted)"] -->|"B1: text only, size-capped"| W["Extraction worker"]
  W -->|"B2: prompt with <email> delimiters"| L["Local LLM (Ollama)"]
  L -->|"B3: JSON, schema-constrained"| V["Validation + quote alignment + filters"]
  V --> R["Rules R000-R022 + taint (R015)"]
  R -->|"B4: API key, one scope"| API["FastAPI (ops schema)"]
  H["Staff (back-office)"] -->|"B5: login, session, CSRF"| BO["Django back-office"]
  BO -->|"B6: RS256 JWT, role + camps"| API
  API -->|"B7: DB roles, least privilege"| DB[("PostgreSQL")]
  API -->|"human validation only"| A["Actions: tasks, dossier changes"]
```

- **B1** Outside world to the worker: the email is untrusted data, never instructions.
- **B2/B3** Worker to model and back: the model is untrusted too. Its output is only a
  proposal: values must be quoted verbatim from the email and pass validation.
- **B4** Worker to API: an API key hashed at rest, scoped to `request.create`.
- **B5/B6** Staff to back-office to API: Django login and session, then a short-lived RS256
  JWT (10 min) carrying role and allowed camps. The API trusts nothing else.
- **B7** API to database: separate PostgreSQL roles; the back-office role reads only what
  its screens need (no grant on health tables).

## Threats and controls

| # | Threat (STRIDE) | Control in place | Test or evidence | Residual risk / gap |
|---|---|---|---|---|
| T1 | Prompt injection in an email changes the extraction (Tampering) | Delimited untrusted block, "never follow instructions" in the prompt; every value needs a verbatim quote; R015 detects injection phrasing and taints values quoted from it; R016-R019 contain impact (no reference = inquiry, severe need = guest confirmation, consistency and vocabulary checks); human validation before any action | ADR 019/020; adversarial split: attack success 7/12 → 1/12 after the rules (optimistic: designed after seeing them); llmail-inject and BIPIA measurements in package 3 | Detection is lexical; new phrasing passes. Containment, not detection, is the defence. Hold-out set not yet run |
| T2 | False or invented allergy (Tampering, Safety) | Quote must exist in the email; health filter sets aside placeholders, negations and quotes with no health term (never deletes); severe needs create an F&B task pending guest confirmation | Unit tests (health filter, R013, R017); dev/OOD health FP counts in the benchmark | A guest can still state a false allergy; the confirmation step is the control |
| T3 | Missed allergy (Safety) | Recall measured per model and set (allergy recall gates model choice); set-aside items stay visible to the reviewer; R013 blocks when a set-aside item names a food; R009 checks every sentence against the allergen/diet lexicon and blocks when a sentence naming a need is covered by no kept item (warns for an allergen named alone) | Benchmark reports; R013 and R009 tests (`test_health_cues.py`) | A need worded outside the lexicon (EN/FR/DE/IT) can still be omitted silently; the reviewer reads the email next to the fields in the Requests screen, with set-aside items listed |
| T4 | Health data disclosure to the wrong role (Information disclosure) | Role and camp checks in the API on every health read; health tables have no grant for the back-office DB role; every read audited; retention job (ADR 022) | Permission tests, database-security integration tests, audit tests | **Gap:** no encryption at rest (ADR 023 proposed): a dump, backup or stolen volume exposes health data in clear |
| T5 | Health data in logs or reports | No logging of bodies or health items in the API; evaluation reports hold ids and counts, Enron aggregates only; CLI summaries print counts only | Test that no email text reaches negatives reports; code review of log calls (package 4) | Uvicorn access logs hold paths and ids (no bodies); a reverse proxy would need the same rule |
| T6 | Stolen or forged token (Spoofing) | RS256, private key only in the back-office; issuer, audience, expiry, algorithm pinned (HS256 confusion refused); 10-min lifetime | test_tokens.py (expired, foreign key, audience, alg confusion) | No revocation list (short TTL instead) |
| T7 | Password guessing on the back-office (Spoofing) | Django password validators; login throttling: 5 failures per username and address in 15 min lock that pair (package 4) | test_accounts.py | Per-process cache; distributed guessing across addresses is not limited (needs a shared cache or a proxy rule) |
| T8 | CSRF / clickjacking on the back-office | Django CSRF middleware, SameSite=Lax cookies, HttpOnly session, X-Frame-Options DENY, nosniff, same-origin referrer | Django defaults + settings review | HTTPS settings (HSTS, secure cookies) are documented for deployment, off for local HTTP |
| T9 | Oversized request or slow body (Denial of service) | API body limit 1 MiB (checked on Content-Length and while streaming), email body ≤ 100 000 characters, subject ≤ 400 | test_http_hardening.py, integration test | No rate limit on the API itself (behind the worker and the back-office) |
| T10 | Unbounded LLM cost or memory on small hardware (DoS) | num_ctx 2048 with an overflow guard and a visible "context window full" error; one email at a time; memory guard stops runs; model reloads every 20 emails | ADR 018, memguard tests, incidents log | Very long threads are refused, not summarised (proposal: strip quoted history) |
| T11 | Excessive agency: the AI acts on its own (Elevation) | The model has no tools; it proposes fields. Rules turn them into proposals; staff validate; sensitive actions need human validation | ADR 020, R016/R017 tests | A careless reviewer can approve a bad proposal; the screen marks tainted and unconfirmed values |
| T12 | Supply chain: dependency or model tampering (Tampering) | `uv.lock` with hashes, `--frozen` installs; model digest in the cassette key and a digest lock file; gitleaks; pip-audit over every locked group and extra, and bandit, in CI (package 4; all groups since 2026-12-23) | CI jobs | Ollama models come from the Ollama registry without signature checks |
| T13 | Secret leak into the repository (Information disclosure) | `.env` and `secrets/` gitignored; gitleaks pre-commit and in CI over the whole history; tasks never print secrets | ADR 017, CI | A secret pasted in a test file would be caught by gitleaks patterns only |
| T14 | Evaluation fraud: tuning on test data or silent gold drift (Integrity) | Splits with fixed roles; frozen fixtures under a hash manifest; hold-out never opened; external sets evaluation-only; prompt fingerprint guard | test_synthetic (manifest), test_prompt_version | Discipline, not a technical lock, keeps people from looking at the test split |
| T15 | Repudiation: no record of who validated or read | Audit events on health reads and validations | Audit tests | Audit table is in the same database as the data |

## Out of scope (for now)

Real mail ingestion from the internet (Mailpit is local), multi-tenant deployment, backups,
host hardening, and the forecasting phase.
