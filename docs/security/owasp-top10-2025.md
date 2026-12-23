# OWASP Top 10:2025: controls, evidence and gaps

Mapping of HolidayOps (FastAPI business API, Django back office, PostgreSQL, local Ollama) to
the [OWASP Top 10:2025](https://top10.owasp.org/2025/). Each row names the controls, the
evidence that keeps them true (a test or a CI gate, preferred over a statement) and what is
still open. LLM-specific risks are in [owasp-llm-top10.md](owasp-llm-top10.md); the threat
model is [threat-model.md](threat-model.md); ASVS 5.0 Level 1 is scored in
[../readiness/asvs-l1.md](../readiness/asvs-l1.md).

Two categories are new or reshaped in 2025 and get the most detail here: **A03 Software
Supply Chain Failures** and **A10 Mishandling of Exceptional Conditions**.

| | category | controls | evidence | open |
|---|---|---|---|---|
| A01 | Broken Access Control (SSRF included) | Role × action × camp matrix ([permissions.md](../permissions.md)) enforced by the API only; route check `require()` plus object check per camp (`_load_visible`); Django reads through `managed=False` models and writes only through the API; health data served only by the API, audited; the API fetches no URL taken from input (Ollama and API base URLs come from settings) | `tests/permissions/test_matrix_api.py` (every role × action, allowed and denied), `test_matrix_doc.py` (doc = code); E2E allow/deny parity UI vs API; gate proof: removing the camp check fails 4 roles | - |
| A02 | Security Misconfiguration | Security headers middleware, `DEBUG` off, no CORS, request size limit, non-root slim images, `.dockerignore` keeps secrets and caches out, Django clickjacking/nosniff/referrer settings, back-office Content-Security-Policy (`'self'` only, no inline code, no eval) and Permissions-Policy on every answer, static files not shared cross-origin | `tests/unit/test_http_hardening.py`, `test_asvs_api.py`, `test_security_headers.py`, E2E htmx flow with no CSP violation, hadolint (CI), Trivy on both images (nightly), ZAP baseline + API scan (nightly, Medium/High block) | no HTTPS deployment (open risk) |
| **A03** | **Software Supply Chain Failures** | See below | | base images by tag, not digest |
| A04 | Cryptographic Failures | RS256 JWT (private key only in the back office), API keys stored as hashes, Django's password hasher, secrets only in `.env` (gitignored), gitleaks | `test_api_auth.py`, ADR 005/006/017, secret scan job | no TLS locally; column encryption of health data (ADR 023 proposed) |
| A05 | Injection | SQLAlchemy and Django ORM with bound parameters, no string SQL with input; template autoescaping; prompt injection treated as untrusted data (ADR 019) with quote verification | bandit and CodeQL (security-extended) in CI; `test_asvs_l1.py` escaping; Schemathesis contract fuzzing; injection benchmarks (LLMail-Inject, BIPIA) | - |
| A06 | Insecure Design | Threat model; no sensitive action without human validation (every request created `needs_review`); impact containment rules (ADR 020); data minimisation (health views per role) | rules tests, E2E role scenarios, ML Test Score rubric | - |
| A07 | Authentication Failures | Login throttling, password policy and change, session rotation on login, sessions ended on password change, short JWT lifetime (600 s), deactivated users refused | `backoffice_tests/test_asvs_l1.py`, `test_accounts.py`, `test_api_auth.py` | no MFA (local staff tool; decide before exposure) |
| A08 | Software or Data Integrity Failures | Signed tokens; every extracted value carries an exact quote checked against the source text; canonical email text versioned (ADR 026); recorded model answers fingerprinted by prompt and schema; no auto-update at runtime | alignment and canonical-text tests, cassette format checks, SHA-pinned CI actions | - |
| A09 | Security Logging and Alerting Failures | Audit events for health reads and request reviews; logs hold no body or health text; the 503 handler logs the exception type only (its text can hold SQL parameters) | E2E log checks, audit tests (`test_api_dossiers.py`) | no alerting (local deployment); decide with monitoring scope |
| **A10** | **Mishandling of Exceptional Conditions** | See below | | worker queue and retry |

## A03 Software Supply Chain Failures

| control | where | gate |
|---|---|---|
| Locked, hashed dependency set; installs with `--frozen` | `uv.lock` | `uv lock --check` (merge-ready), every CI job installs frozen |
| Exact pins for Python dependencies and every GitHub Action by commit SHA | `pyproject.toml`, workflows | `infra/ci/check_pins.py` (CI, merge-ready) |
| Known vulnerabilities block | pip-audit on every locked package (all groups and extras; export coverage checked against `uv.lock`; canary must fail on a known-vulnerable pin), GitHub dependency review on PRs; tracking tools with unfixed advisories kept out of the lock with a dated review (ADR 027) | CI `security` and `dependency-review` jobs, merge-ready, `tests/unit/test_dependency_audit.py` |
| New vulnerable or disallowed dependencies on a PR | dependency-review action | CI (needs the dependency graph: owner setting, open risk) |
| Licences of runtime dependencies | `docs/security/license-policy.md` | CI `licenses` job |
| Image contents | Trivy (HIGH/CRITICAL with a fix fail) + CycloneDX SBOM per image | nightly "Deep gates" |
| Static analysis of our own code | CodeQL security-extended, bandit | CI |
| Update flow | Dependabot (uv, actions, docker), grouped weekly | `.github/dependabot.yml` |
| Repository posture | OpenSSF Scorecard (weekly, results from `main`) | `scorecard.yml` |
| Models | Ollama models by explicit tag; benchmark fingerprints; no model downloaded at runtime | `owasp-llm-top10.md` LLM03 |

**Gaps.** Base images use `python:3.12-slim` by tag: pin by digest (Dependabot's docker
ecosystem then proposes updates) before any exposed deployment. The nightly web job installs
Lighthouse CI and puppeteer with exact versions but without a lock file (a CI-only tool, not
shipped).

## A10 Mishandling of Exceptional Conditions

| condition | behaviour | test |
|---|---|---|
| Database unreachable | 503 + `Retry-After`, fixed message, no driver text or stack trace | `tests/unit/test_faults.py` (mutation-checked: without the handler the test sees a 500) |
| Database connection lost | pool pre-ping replaces it; never a 500 | `tests/integration/test_faults.py` |
| Oversized body | 413 before the body is read (declared and chunked) | `test_http_hardening.py`, `test_faults.py` |
| NUL byte in a query string or JSON body | 422 before any route touches PostgreSQL (which refuses NUL in text: was a 500); the value is never echoed | `test_nul_bytes.py`, `test_api_dossiers.py`, contract test |
| Malformed body | 422 naming the field | `test_faults.py`, Schemathesis |
| LLM unreachable, invalid JSON, context window full | failed outcome with its reason; one re-ask for invalid JSON only; truncated prompts refused, never trusted; nothing invented | `test_faults.py`, extractor and LLM client tests |
| Unexpected server error | generic 500 (API: no debug; Django: `DEBUG` off, plain error page) | `test_faults.py` leak checks |
| Business API down, seen from the back office | "Business API unavailable" on the page | `backoffice_tests/test_dashboard.py` |
| Memory pressure on the target PC | heavy steps refuse to start under 2 GB free (exit 2) | `tests/unit/test_tasks_guard.py` |

**Gap.** No ingestion worker yet, so no durable queue or retry when Ollama is down (open
risk in [../readiness/open-risks.toml](../readiness/open-risks.toml)).
