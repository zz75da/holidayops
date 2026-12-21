# ADR 017: Secret scanning with gitleaks

**Status:** Accepted (phase 1)

## Context

The repository is public. It handles Zoho OAuth tokens, database passwords and JWT keys.

## Decision

`.env`, `.env.*` (except `.env.example`), `secrets/`, `*.pem`, `*.key` are git-ignored.
**gitleaks** runs as a pre-commit hook and as a CI job over the full history, with
`.gitleaks.toml` extending the default rules with Zoho token/client-id patterns and a rule for
non-empty secrets assigned in dotenv files. `tasks.ps1` never prints secret values.

## Consequences

+ Two independent barriers (ignore rules + scanning) before anything reaches GitHub.
- The pre-commit hook bootstraps a Go toolchain on first run (~100 MB, once).
