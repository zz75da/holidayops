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

## Allowlists (amended 2026-12-22)

Two narrow allowlists, each with its reason in `.gitleaks.toml`:

- the throwaway password of the ephemeral test database (`test-only-*`);
- the sha256 request keys of LLM cassettes (`evaluation/cassettes/*.jsonl`): the default
  `generic-api-key` rule reads `"key": "<64 hex>"` as a credential. Both conditions must hold
  (that path **and** exactly 64 lowercase hex characters), so any other secret pasted into a
  cassette is still reported.
