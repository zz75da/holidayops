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

Enforcement: pip-audit fails CI on **any** known vulnerability in the locked dependencies, so
a vulnerable package cannot be merged; Trivy (nightly and pre-merge) fails on fixable HIGH and
CRITICAL vulnerabilities in the images; Dependabot opens update PRs weekly. A vulnerability
without a fix is recorded in `docs/merge-readiness.md` (open risks) with its mitigation.

## Supported versions

Only the default branch.
