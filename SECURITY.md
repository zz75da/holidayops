# Security policy

HolidayOps is a portfolio project about a **fictional** operator; all data in this repository
is synthetic. It is not run as a public service. Reports are still welcome and handled as
below.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** ("Report a vulnerability" on the
Security tab of this repository). Do not open a public issue for a security problem, and do
not include real personal data in a report.

Expect an acknowledgement within 7 days and an assessment within 14 days. Fixes are released
on the default branch; the advisory credits the reporter unless they ask otherwise.

## Scope

In scope: the code in this repository (FastAPI API, Django back-office, extraction core,
CI workflows, Dockerfiles). Out of scope: third-party services and models (report those
upstream), findings that need a modified local setup with secrets you created, and the
synthetic data itself.

## Remediation time frames

Applies to the code and to third-party components (Python packages, base images, actions),
counted from the day the issue is known (report, pip-audit, Trivy, Dependabot, CodeQL):

| Severity (CVSS v3/v4) | Fix or mitigation |
|---|---|
| Critical (9.0-10) | 7 days |
| High (7.0-8.9) | 14 days |
| Medium (4.0-6.9) | 30 days |
| Low (< 4.0) | next planned dependency update (at most 90 days) |

Enforcement: pip-audit fails CI on **any** known vulnerability in **every** locked package:
runtime and every dependency group (`dev`, `e2e`, `mutation`, `tracking`) and extra
(`infra/ci/dependency_audit.py` first proves the export covers the whole `uv.lock`, and a
canary step proves pip-audit still fails on a known-vulnerable pin). GitHub dependency review
fails a PR that adds a vulnerable dependency. Trivy (nightly and pre-merge) fails on fixable
HIGH and CRITICAL vulnerabilities in the images; Dependabot opens update PRs weekly. A
vulnerability without a fix is never waived in the gates: the package leaves the lock, or the
risk is recorded in `docs/readiness/open-risks.toml` with a `review_by` date that makes
`merge-ready` blocking once it passes.

## Accepted third-party exceptions

| Component | Why it is accepted | Review |
|---|---|---|
| Local tracking tools outside `uv.lock` (ADR 027): full `mlflow==3.19.0` (UI, server) and `trackio==0.47.1`, run with pinned `uvx` / `uv run --with` | They pull **orjson 3.13.0** (GHSA-x24x-6cph-g679 critical, GHSA-gxwc-9pfr-x84p and GHSA-8w9h-qcf8-jg86 high, GHSA-xx49-6mph-j9xm moderate) and **pillow 13.0.0** (GHSA-rr9w-vmjp-9cg9 moderate, ImageMath), unfixed upstream as of 2026-12-23. Removed from the project lock so no gate carries an exception; they run only on the owner's machine, bound to 127.0.0.1, on the project's own report files; never in CI or an image. Dependabot and pip-audit cannot see them | dated entry in `docs/readiness/open-risks.toml` (`review_by`) |
| `text-unidecode` 1.3 (OpenSSF Scorecard 2.2, below the dependency-review warning threshold of 3) | Test-only: `pytest-playwright` -> `python-slugify` -> `text-unidecode`, in the `e2e` group; never installed in an image. No known vulnerability (pip-audit audits it) | with the next Playwright update |

`graphql-relay` (Scorecard 2.8) left the lock with the full `mlflow` package (it came from
`mlflow` -> `graphene`); nothing at runtime pulled it.

## Supported versions

Only the default branch.

## Security documentation

- [OWASP Top 10:2025 mapping](docs/security/owasp-top10-2025.md) (controls, evidence, gaps)
- [Threat model](docs/security/threat-model.md) and
  [OWASP Top 10 for LLM applications](docs/security/owasp-llm-top10.md)
- [DPIA-lite](docs/security/dpia-lite.md) for guest, health and diet data
- [OWASP ASVS 5.0 Level 1](docs/readiness/asvs-l1.md) and accepted ZAP alerts
  ([zap-accepted.toml](docs/security/zap-accepted.toml))
