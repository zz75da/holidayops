# ADR 001: uv workspace monorepo

**Status:** Accepted (phase 1)

## Context

Three Python deliverables (framework-free core, FastAPI API, Django back-office) share domain
code (enums, permission matrix, JWT handling) and must stay in lockstep. The host Python is 3.9;
the project targets 3.12 without admin rights on Windows.

## Decision

One repository, one **uv workspace** (`packages/holidayops_core`, `services/api`,
`services/backoffice`), one `uv.lock`. uv installs Python 3.12 itself. Docker images install a
single member with `uv sync --package <name> --frozen --no-dev --no-editable`.

## Consequences

+ One lock file, reproducible builds, `holidayops_core` imported by both services.
+ Fast installs (uv), free and open source (MIT/Apache-2.0).
- Contributors need uv (documented in the README; `winget install astral-sh.uv`).
