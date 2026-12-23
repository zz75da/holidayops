# HolidayOps

Operations platform for **Southern Cross Collection**, a *fictional* operator of six holiday resorts in
Australia (New South Wales, Western Australia, Queensland, Murray River). Portfolio project for a Python
backend / data / AI role: one coherent, tested system where AI adds measurable value and every
sensitive action goes through human validation.

- **Local-first, zero cost**: no cloud account, no paid API, no credit card. Runs on
  Windows 11 + Docker Desktop with a 4 GB GPU.
- **100 % synthetic data**; every camp, person and document is invented
  (see [design assumptions](docs/assumptions.md)).

> **Status: phase 1 (foundation) complete.** Emails & AI (phase 2), rates and pricing (3),
> data pipelines and the end-to-end demo (4) come next. See the [roadmap](#roadmap).

## Why the domain is fictional

The project is published openly, so it runs a **fictional** holiday operator with invented
resorts, guests and bookings: nothing in the repository describes a real company, and the
emails, allergies and dossiers can be shown without exposing anyone. The architecture is not
tied to that operator. Email extraction with verified quotes, health-data permissions, human
validation and the rules engine apply to any hospitality operator, safari lodges included.

Every brand-specific value (operator name, country, resorts and their aliases, closures,
booking-reference prefix, mail domain) lives in one versioned file,
[`packages/holidayops_core/src/holidayops_core/domain/domain.json`](packages/holidayops_core/src/holidayops_core/domain/domain.json).
The extraction prompt, resort catalogue, email generator, API seed and back-office header read
it; a test swaps it for another operator and checks that no default brand text is left in the
prompt. A new operator is a new `domain.json`. It changes the prompt, so the prompt version and
fingerprint must be bumped and the benchmark re-run before any answer is recorded.

## Architecture

```mermaid
flowchart LR
  BO["Django back-office<br/>auth · roles · HTMX UI"] -- "RS256 JWT" --> API["FastAPI<br/>business logic"]
  BO -. "read-only" .-> PG[("PostgreSQL 16")]
  API --> PG
  W["Extraction worker"] -- "API key" --> API
  W --> OL["Ollama (local LLM)"]
  MP["Mailpit"] --> W
  AF["Airflow"] --> API
  AF --> DBT["dbt"] --> PG
  MB["Metabase"] --> PG
```

FastAPI owns the `ops` schema and every business rule (Alembic migrations only). Django handles
authentication, roles and screens, **reads** business tables through read-only models and
**writes only through the API**, with a short-lived RS256 JWT carrying the user's role and camps.
PostgreSQL roles enforce this split. Details: [docs/architecture.md](docs/architecture.md),
[data model](docs/data-model.md), [permission matrix](docs/permissions.md),
[decision records](docs/adr/README.md).

| Layer | Technology |
|---|---|
| Business API | FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Back-office | Django 5.2 LTS, HTMX, Alpine.js, django-unfold |
| Database | PostgreSQL 16 (`ops`, `audit`, `backoffice`, `raw`, `staging`, `marts`) |
| AI (phase 2) | Ollama, Pydantic + Instructor, quote alignment (LangExtract-style) |
| Data (phase 4) | Airflow 3, dbt-postgres, Metabase, Looker Studio export |
| Quality | pytest, ruff, mypy (strict), pre-commit, gitleaks, GitHub Actions |

## Windows prerequisites

1. **Windows 11 + WSL2 + Docker Desktop** (WSL2 backend). Python is *not* required on the host
   for running the stack; for development install **uv** (`winget install --id=astral-sh.uv -e`),
   which installs Python 3.12 for the project.
2. **Cap the Docker VM so Windows keeps enough memory.** On a 16 GB machine running an IDE
   and a browser, 6 GB is enough for the `core` profile and the tests. Create or edit
   `%USERPROFILE%\.wslconfig`, then run `wsl --shutdown` and restart Docker Desktop:

   ```ini
   [wsl2]
   memory=6GB       # core ~1 GB, data ~2.5 GB: do not run both with the test database
   processors=4
   swap=4GB
   ```

   During phase 2 (LLM benchmark on the same machine) the VM is lowered to `memory=4GB`, which
   covers `core` and the throwaway test database. **Phase 4 (Airflow, profile `data`) needs it
   raised back to 6 GB.**

3. **Check memory before any heavy step** (model download, benchmark, image build, full
   integration suite), ideally with the browser closed:

   ```powershell
   .\tasks.ps1 mem   # RAM, commit, free disk C: and the top 15 processes
   ```

   It exits with code 2 when free RAM is below 2 GB or commit use is above 80 % of the limit.
   The heavy tasks (`up`, `test-db`, `test`, `check`, `bench-llm`) run this check themselves
   before starting anything and abort with exit code 2 on a STOP reading. Never start every
   profile at once.

   **Quitting Docker Desktop does not stop the WSL VM.** `vmmemWSL` keeps its RAM (4.9 GB was
   seen) until you run `wsl --shutdown`. Do that before a step that needs no Docker, such as a
   `bench-llm` run against native Ollama. `.\tasks.ps1 mem [next-task]` prints this hint when
   `vmmemWSL` holds more than 1 GB, unless `next-task` needs Docker (`up`, `test-db`, `test`,
   `check`).

   When the guard trips **while the test database runs**, part of the VM's RAM is often the
   Linux page cache (file data it can re-read). `.\tasks.ps1 drop-docker-cache` asks Docker
   Desktop's WSL kernel to drop it (after a `sync`; no setting changed, no container stopped)
   and prints free RAM before and after; then run the step again. It is never run
   automatically.
4. **LLM: native Windows Ollama** ([ADR 018](docs/adr/018-native-windows-ollama.md)). Install
   it from ollama.com, then set its limits once (user environment) and restart the Ollama app:

   ```powershell
   [Environment]::SetEnvironmentVariable('OLLAMA_MAX_LOADED_MODELS', '1', 'User')
   [Environment]::SetEnvironmentVariable('OLLAMA_NUM_PARALLEL', '1', 'User')
   [Environment]::SetEnvironmentVariable('OLLAMA_KEEP_ALIVE', '2m', 'User')
   ```

   Models live in `%USERPROFILE%\.ollama\models` (or `OLLAMA_MODELS`). With an NVIDIA GPU it
   is used directly; without one Ollama runs on CPU (slower, same results). A Docker fallback
   exists (`.\tasks.ps1 up ollama-docker -Gpu`) for machines without native Ollama.
5. **Removing a model and reclaiming disk.**
   - Native Ollama: `ollama list`, then `ollama rm <tag>`; the space is freed at once.
   - Docker fallback: `docker exec holidayops-ollama-1 ollama rm <tag>` (and
     `docker image rm ollama/ollama:0.40.25` if you no longer need it). The Docker Desktop
     virtual disk does **not** shrink by itself; compact it afterwards:

     ```powershell
     docker system prune          # optional: unused images and build cache
     # Quit Docker Desktop (tray icon > Quit), then:
     wsl --shutdown
     # In an *administrator* PowerShell (diskpart works on Windows 11 Home):
     diskpart
     #   select vdisk file="%LOCALAPPDATA%\Docker\wsl\disk\docker_data.vhdx"
     #   attach vdisk readonly
     #   compact vdisk
     #   detach vdisk
     #   exit
     ```

     Replace `%LOCALAPPDATA%` with the full path (diskpart does not expand variables). On
     Windows Pro, `Optimize-VHD -Path <vhdx> -Mode Full` does the same.
6. **Disk**: about 3 GB of images for the stack, plus about 9.6 GB for the three benchmark
   models (2.5 GB once only the chosen model is kept). `.\tasks.ps1 disk` shows Docker usage,
   `.\tasks.ps1 clean` removes everything this project created in Docker.

## Quick start

```powershell
git clone https://github.com/zz75da/holidayops.git; cd holidayops
.\tasks.ps1 init-env     # .env from .env.example, local secrets generated (never displayed)
.\tasks.ps1 keys         # RS256 key pair in .\secrets (git-ignored)
.\tasks.ps1 up core      # postgres, api, backoffice, mailpit
.\tasks.ps1 seed         # 6 camps, demo dossiers/tasks, one demo user per role
.\tasks.ps1 demo-requests  # 8 requests for the Requests screen, from recorded model answers
```

| URL | What |
|---|---|
| http://localhost:8080 | Back-office (log in with a demo user) |
| http://localhost:8080/admin/ | Users and roles (log in as `admin`) |
| http://localhost:8000/docs | API (OpenAPI); business routes under `/v1`, probes `/health` and `/health/ready` (ADR 024) |
| http://localhost:8025 | Mailpit |

## Demo accounts

Created by `.\tasks.ps1 seed`. **Password**: the `DEMO_USER_PASSWORD` value that `init-env`
generated in your local `.env` (it is never written in the repository or printed by the tasks).

| Username | Role | Camps | Typical view |
|---|---|---|---|
| `resa` | Reservations | all | requests to validate, all dossiers, full health data |
| `fnb.kop` | F&B (restauration) | KOP | KOP F&B queue; allergy details from 7 days before arrival |
| `fnb.crt` | F&B | CRT | CRT F&B queue (stay in 60 days: flag only) |
| `hk.kop` | Housekeeping | KOP | KOP housekeeping queue; "dietary requirement to check" flag |
| `act.kop` | Activities | KOP | KOP activities queue; flag only |
| `guest` | Guest relations | all | requests and dossiers, no health data |
| `finance` | Finance | all | dossiers, quotes, invoices, rates (read-only), reconciliation |
| `purchasing` | Purchasing | KOP, BAO, RIV | rates (approval), anonymous guests per night, logistics queue |
| `manager.kop` | Camp manager | KOP | everything about KOP, including health data |
| `admin` | Admin | – | users and roles only; no business or health data |

## Commands

Windows: `.\tasks.ps1 <task>`. Linux/macOS/CI: `make <task>` (same names).

| Task | What it does |
|---|---|
| `init-env` | Create `.env` from `.env.example`, generate missing secrets (values never printed); checks `.env` is git-ignored |
| `keys` | Generate the JWT key pair in `./secrets` (never overwrites) |
| `install` | `uv sync --all-packages` + install pre-commit hooks |
| `up [profiles] [-Gpu]` | Start Compose profiles (default `core`; e.g. `up core ai -Gpu`), build images, wait until healthy |
| `down`, `ps`, `logs [service]` | Stop (volumes kept), status, follow logs |
| `seed` | Reference + demo data (API) and demo users (Django) |
| `demo-requests` | Insert the 8 demo requests (recorded model answers, no model run; idempotent) |
| `service-account <name> <scopes...>` | Create a scoped API key, printed once |
| `purge-health [--dry-run] [--days N]` | Purge health and diet data N days after departure (ADR 022); counts only in the output |
| `test-db` / `test-db-down` | Throwaway PostgreSQL for tests (tmpfs, port 55432) |
| `test` | Full test suite with coverage (needs `test-db`) |
| `test-unit` | Tests that need no database |
| `e2e` | Heavy: browser E2E suite on a fresh test database, stopped afterwards; writes `docs/e2e-report.md` |
| `lint`, `format`, `typecheck`, `check` | ruff, ruff format, mypy strict; `check` = lint + typecheck + test |
| `secrets-scan` | gitleaks over the working tree |
| `zoho-auth`, `zoho-check` | Zoho CRM OAuth setup and read-only check (see below) |
| `clean` | Remove this project's containers, volumes, built images and caches (nothing outside the repo) |
| `disk` | `docker system df` |
| `gen-emails` | Generate new synthetic multilingual emails with gold labels and quotes (JSONL); the benchmark reads the frozen fixtures in `evaluation/datasets/` |
| `review-sheet` | Write `evaluation/review_sheet.csv`: 40 emails to grade by hand |
| `mem` | RAM, commit, free disk and top processes; run before and after heavy steps |
| `drop-docker-cache` | Windows: drop the page cache of Docker Desktop's WSL VM when the guard trips with the test DB running (explicit only) |
| `merge-ready` | Heavy: every local fast gate, CI and CodeQL for HEAD and a Deep gates run under 24 h (via `gh`) → [docs/merge-readiness.md](docs/merge-readiness.md), READY / NOT READY |
| `load-test` | Heavy: 50 Locust users against the API (uvicorn) on the test DB (run `test-db` first) → `perf-results/load-test.md`, fails over the [budgets](docs/readiness/performance-budget.md) |
| `bench-llm [args]` | Heavy: model benchmark on native Ollama (`bench`, `validate`, `--offline` to replay cassettes), memory readings before/after; then `tracking-sync` |
| `tracking-sync` | Log every benchmark report not logged yet to local MLflow (`.mlflow/`) and Trackio (`.trackio/`); idempotent, never the test split ([ADR 027](docs/adr/027-experiment-tracking.md)) |
| `champion` | Register qwen3 (prompt `.6`) as `email-extraction@champion` in the MLflow registry |
| `tracking-compare --prefix <folder>` | Comparison table of logged runs, read back from MLflow (`--split`, `--out`) |
| `mlflow-ui`, `trackio-ui` | MLflow UI on http://127.0.0.1:5000, Trackio dashboard on http://127.0.0.1:7860. Both run as isolated, pinned tools (`uvx`), outside `uv.lock`: they pull packages with unfixed advisories, so they never enter the project lock, CI or an image ([ADR 027 amendment](docs/adr/027-experiment-tracking.md#amendment-23-december-2026-tools-outside-the-project-lock)); the `tracking` group holds only the `mlflow-skinny` client |
| `publish-dashboard [--dry-run]`, `publish-eval-dataset [--dry-run]` | Owner only: Trackio project to a private HF Space, synthetic dev/validation/OOD/adversarial sets to a private HF dataset. Reads `HF_TOKEN`, `HF_TRACKIO_SPACE`, `HF_DATASET_REPO` from `.env`, refuses without the token, never prints it |
| `demo` | Phase 4 |

## Permissions in one paragraph

Role (what you can do) × camp scope (whose data you see), defined once in
`holidayops_core.permissions` and verified against [docs/permissions.md](docs/permissions.md) by
tests. **Allergies are health data**: Reservations and camp managers see details; F&B sees them
only from 7 days before arrival until departure; Housekeeping and Activities only see "dietary
requirement to check"; everyone else, including the admin, sees nothing. Every read is written to
an append-only audit log, and Django's database role cannot read health tables at all.
Accounts are deactivated, never deleted.

## Requests screen

`/requests/` in the back-office (Reservations and camp managers review; F&B, Housekeeping and
Activities read within their camps). Split view: the email on the left with every quote the
model gave highlighted (fields, health items, and spans flagged as possible prompt injection);
on the right the extracted fields with confidence (below 0.85 is marked), rule findings,
department tasks, and the health items that were kept or set aside by the health filter.
Offsets refer to one canonical email text ("Subject:" line, blank line, body;
`canonical_email_text`, versioned, [ADR 026](docs/adr/026-canonical-email-text.md)), built the
same way by the extractor, the evaluation, the ingestion body and checked by the screen; a
test follows the 8 demo emails from the worker body through the API and database to the
rendered highlights.

- **Validate / Correct / Reject** go through the FastAPI endpoints; a correction records the
  previous value, who changed it and when, and is audited (`request.corrected`).
- **Category is advisory**: prefilled when the model gave one (the reviewer checks it), shown
  as *to choose* when it gave none. The API refuses to validate until the reviewer picks one;
  a chosen category that differs from the model's is recorded as a correction.
- Tasks waiting on the guest are shown as *pending guest confirmation*.
- **R009** checks every sentence of the email against the allergen and diet lexicon
  (EN/FR/DE/IT, with Open Food Facts terms): a sentence naming a need that no kept health item
  covers blocks validation; one naming only an allergen is a warning.
- A blocking finding such as R015 (instructions found in the email) blocks validation until a
  reviewer clears it with a **written reason** (10 characters minimum), stored and audited
  (`request.finding_cleared`). Values the injected text may have influenced are marked
  *tainted*.
- Health details appear only for the roles and time window in
  [docs/permissions.md](docs/permissions.md); others see a flag or nothing. Each detail read is
  written to the audit log by the API.
- Empty, API error (502), not found and permission-denied states; forms use labelled controls,
  native keyboard order and visible focus.
- For roles without the full health view, the API also hides the messages of findings about a
  health item (R017 says the need is severe); code and level stay visible.

![Requests list](docs/screenshots/requests-list.png)
![Split view: email with highlighted quotes, fields, findings, tasks, health items](docs/screenshots/request-split-view.png)
![R015: validation blocked until a reviewer clears it with a written reason](docs/screenshots/request-r015-blocked.png)
![R015 cleared: the reviewer's name and written reason stay on the finding](docs/screenshots/request-r015-cleared.png)
![Request corrected and validated: the confirmation after the review](docs/screenshots/request-validated.png)
![Severe allergy: the F&B task is held until the guest confirms](docs/screenshots/task-pending-guest-confirmation.png)
![Permission denied: Finance opening a request gets the 403 page, and the attempt is recorded](docs/screenshots/permission-denied.png)
![MLflow: the four models screened on the same 10 dev emails under prompt .6](docs/screenshots/mlflow-model-comparison.png)

Screenshots from the E2E suite (synthetic data; `tasks.ps1 e2e`); the MLflow view from the local tracking store (`evaluation/tools/mlflow_screenshot.py`). The 8 demo requests (`demo-requests`) are
synthetic dev and adversarial emails whose qwen3 answers were recorded: severe allergy pending
guest confirmation, cancellation without reference, R015 injection, modification, set-aside
health items, clean booking, a second resort, and a request with no category.

## Zoho CRM (optional)

The CRM sync (phase 4) uses a local mock unless Zoho credentials are present. To connect a real
Zoho CRM account (EU data centre):

1. In https://api-console.zoho.eu create a **Self Client**; put its id and secret in `.env`
   (`ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`). `ZOHO_ACCOUNTS_URL` / `ZOHO_API_DOMAIN` default to the
   EU endpoints.
2. In the Self Client, **Generate Code** with scope
   `ZohoCRM.users.READ,ZohoCRM.settings.fields.READ,ZohoCRM.modules.contacts.ALL,ZohoCRM.modules.deals.ALL`.
3. `.\tasks.ps1 zoho-auth` and paste the code in the hidden prompt: the refresh token is written
   to `.env`, never displayed or logged.
4. `.\tasks.ps1 zoho-check`: read-only calls (current user, Contacts and Deals fields).

Standard modules are used: **Contacts** = client, **Deals** = holiday dossier.

## Tests and quality

```powershell
.\tasks.ps1 install
.\tasks.ps1 test-db
.\tasks.ps1 check
```

**1179 tests**, 97 % coverage overall (core 98 %), ruff and mypy strict clean.

**API contract** (`tests/integration/test_api_contract.py`): Schemathesis generates requests
for every `/v1` operation from the OpenAPI schema and calls the app in-process (ASGI) with a
Reservations token; it fails on a 5xx, a response that does not match its schema, or a status
code the schema does not document. Error responses (400, 401, 403, 404, 409, 413, 422) are
documented on every router. One check is excluded with its reason: `positive_data_acceptance`,
because the API answers some schema-valid bodies with a documented business 422 (unknown
resort, blocker not cleared). Migrations: upgrade head → downgrade base → upgrade head and
`alembic check` already run in the tests job.

**E2E acceptance suite** (`.\tasks.ps1 e2e`, CI job `e2e`): 44 checks in a real browser
(Playwright, Chromium headless shell) on the Django live server, with the API in-process and a
fresh test PostgreSQL; it writes [docs/e2e-report.md](docs/e2e-report.md). Each role is driven
through its screens (Reservations review flows, R015 clearance, missing category, F&B and
Housekeeping masking, Finance/Purchasing/Admin limits, 403 pages, logout, cookie flags, CSRF,
labels and keyboard, axe-core with no serious or critical violation), and the `/v1` endpoints
behind the screens are checked for the same allow/deny and for no health data or email text in
responses and logs. Failure artefacts (screenshot, HTML, trace) go to `test-results/`.
Highlights:

- `tests/permissions/`: the Markdown matrix is parsed and compared with the code; the real API
  is called for every role × own camp / other camp × endpoint (~160 cases).
- `tests/integration/test_database_security.py`: PostgreSQL itself refuses Django's role access
  to health data and writes to business tables; the audit log refuses UPDATE/DELETE/TRUNCATE.
- `tests/unit/test_tokens.py`: expired, foreign-key, wrong-audience and algorithm-confusion
  (HS256) tokens are rejected.
- `tests/unit/test_extractor.py`: the extractor runs over all 240 synthetic emails with an
  oracle client answering the gold labels; every quote must align **exactly** at the right
  code-point offsets, and confidence penalties may only appear on tagged hard cases.
- `services/backoffice/backoffice_tests/`: per-role dashboards and Requests screen (no health detail in HTML for roles without the full view, audited reads, R015 clearance and correction flows),
  HTMX action writing through the real FastAPI app.

CI (GitHub Actions, every action pinned by commit SHA): gitleaks over the full history, a
security job (lock-file check, pip-audit on every locked package — all dependency groups and
extras, with a coverage check against `uv.lock` and a canary that must fail — bandit with
justified exclusions), runtime licences against the policy, hadolint, dependency review,
ruff + mypy + OpenAPI contract + readiness rubrics, tests against a PostgreSQL 16 service with
coverage gates (core ≥ 90 %), E2E, Docker image builds, CodeQL. **Maintainability** (ISO
25010): xenon (no block worse than C in core and API), radon maintainability index (none
below 10), vulture with a reviewed whitelist, pylint duplicate code (6 lines),
import-linter contracts (the core imports no service; API and back office independent).
SQL: list endpoints run the same number of statements whatever their size
(`tests/integration/test_query_counts.py`); fault tests cover the database down or lost,
Ollama down, malformed and oversized emails ([performance budget](docs/readiness/performance-budget.md)).

**Deep gates** (nightly, and on demand as `pre-merge`): mutation testing of the critical
modules (score ≥ 70 %, survivors listed with decisions), Trivy + CycloneDX SBOM per image,
performance smoke and a 50-user Locust load test against the budgets, Lighthouse CI on the
request list and detail (LCP < 2.5 s), ZAP baseline + API scan (Medium/High block unless
accepted in writing). `.\tasks.ps1 merge-ready` gathers everything into
[docs/merge-readiness.md](docs/merge-readiness.md); required checks are listed in
[docs/readiness/branch-protection.md](docs/readiness/branch-protection.md). `dbt build` joins
in phase 4.

## Security and evaluation documents

- [Threat model](docs/security/threat-model.md),
  [OWASP Top 10:2025 mapping](docs/security/owasp-top10-2025.md) and
  [OWASP Top 10 for LLM applications mapping](docs/security/owasp-llm-top10.md), gaps marked;
  [DPIA-lite](docs/security/dpia-lite.md); [security policy](SECURITY.md).
- Readiness: [ASVS 5.0 Level 1](docs/readiness/asvs-l1.md),
  [ML Test Score](docs/readiness/ml-test-score.md),
  [performance budget](docs/readiness/performance-budget.md),
  [EXPLAIN of the top 5 reads](docs/readiness/explain-top5.md).
- [State of the art and pitfalls](docs/state-of-the-art.md): how the design compares with
  current practice, with sources.
- Experiment tracking: [ADR 027](docs/adr/027-experiment-tracking.md) (local MLflow and
  Trackio, registry alias `champion`, challenger promotion, owner-run publishing).
- [Evaluation](evaluation/README.md): frozen datasets, model benchmark, external negative sets,
  and realistic attack sets (LLMail-Inject, BIPIA, Bitext;
  [licences](evaluation/datasets/external/README.md)).

## Repository layout

```
packages/holidayops_core/   domain enums, camp catalogue, permission matrix + policy, JWT,
                           extraction (LLMClient, quote alignment), rules engine,
                           synthetic data generators (no framework, no DB)
services/api/              FastAPI app, SQLAlchemy models, Alembic migrations, seed, CLI
services/backoffice/       Django project: accounts (roles, JWT), read-only ops models, dashboard,
                           Requests screen (split view, review through the API)
infra/postgres/            roles, databases and schemas bootstrap (shared with the tests)
tests/                     unit, integration, permissions (API + DB)
evaluation/                review sheet, model benchmark and evaluation reports
docs/                      architecture, data model, permissions, ADRs, assumptions, AI log
```

## Known limitations (phase 1)

- The Requests screen works on requests already in the database; live Mailpit ingestion into
  the screen is not wired yet.
- No token revocation list: a deactivated user's last token stays valid for at most 10 minutes.
- The F&B health window uses the server's UTC date.
- Local HTTP only; production would add HTTPS, secure cookies and a secrets manager.
- Airflow runs as `standalone` locally (ADR 011); production would split its components.
- The demo video comes with the MVP (phase 4).
- The E2E suite runs the Django live server with the API in-process, not the Compose core stack
  (memory: the stack plus a browser does not fit next to Docker's VM on the 16 GB target).

## Roadmap

| Phase | Content | Status |
|---|---|---|
| 1. Foundation | Repo, Compose profiles, PostgreSQL + roles, Alembic, FastAPI, Django + JWT + unfold, permission matrix and tests, CI, gitleaks, Zoho OAuth scripts | **done** |
| 2. Emails & AI | Synthetic multilingual emails, Mailpit ingestion, Ollama extraction with quote alignment, LLM benchmark (`bench-llm`), rules engine, Requests screen, tasks + notifications, evaluation and calibration report | **in progress**: dataset, extraction core, alignment, rules engine, model benchmark, attack sets, Requests screen done |
| 3. Rates | Generated PDF/XLSX rate cards (incl. degraded ones), fake supplier site + Playwright, pdfplumber -> Docling -> LLM, versioning, pricing engine, explainable quotes | |
| 4. Data | Fake PMS/accounting/payments, Airflow, dbt models and tests, exact reconciliation, FX rates, Zoho sync (or mock), Metabase, Looker Studio export, `tasks demo` + e2e test | |
| 5. After MVP | Fuzzy reconciliation with validation, supply forecasting (fed by the anonymous diet counts), invitations + 2FA, audit screen, demo video; later: extraction schema v6 ([proposal](docs/proposals/schema-v6.md), accepted, scheduled after v1.0: category never null, old and new dates, `normalized_class` from the model, evidence-first health items), second-pass injection classifier (ADR 020) | |

AI-assisted development: corrections made to generated code are logged in
[docs/ai-validation-log.md](docs/ai-validation-log.md).

---

## License

Code: [MIT](LICENSE). Synthetic evaluation dataset (as published by `publish-eval-dataset`):
CC BY 4.0. Open Food Facts allergen synonyms: ODbL 1.0, with attribution
([license policy](docs/security/license-policy.md)).

## Résumé en français

**HolidayOps** simule la gestion opérationnelle de « Southern Cross Collection », un opérateur de centres de
vacances **fictif** (6 resorts en Australie). Projet portfolio pour un poste de développeur
Python backend / data / IA. Tout tourne **en local, sans coût ni carte bancaire** (Windows 11 +
Docker Desktop, GPU 4 Go), avec des **données 100 % synthétiques**.

- **FastAPI** possède le schéma métier et toute la logique ; **Django** gère l'authentification,
  les rôles et l'interface, lit les données en lecture seule et écrit uniquement via l'API, avec
  un **JWT RS256** (rôle + camps autorisés). Les rôles PostgreSQL imposent cette séparation.
- **Permissions** : rôle × périmètre camp, définies dans le code et vérifiées contre
  `docs/permissions.md` par des tests. Les **allergies sont des données de santé** : accès
  détaillé pour Réservations et managers, pour la Restauration seulement de J-7 au départ,
  simple indicateur pour Housekeeping et Activités, rien pour les autres (admin compris) ;
  chaque consultation est journalisée dans un journal d'audit non modifiable.
- **Phase 1 terminée** : socle Docker Compose par profils, PostgreSQL, Alembic, API, back-office,
  matrice de permissions, 282 tests (couverture 98 %), CI GitHub Actions, gitleaks, scripts
  OAuth Zoho (EU). **Phase 2 en cours** : 240 emails synthétiques en 4 langues avec
  étiquettes et citations de référence, client LLM (Ollama, faux, enregistré), alignement des
  citations, moteur de règles ; le benchmark des modèles attend leur téléchargement.
  Prochaines phases : extraction d'emails par LLM local avec citations
  vérifiées, tarifs et devis explicables, pipelines Airflow/dbt et démonstration de bout en bout.
- Démarrage : `.\tasks.ps1 init-env`, `.\tasks.ps1 keys`, `.\tasks.ps1 up core`,
  `.\tasks.ps1 seed`, puis http://localhost:8080.
