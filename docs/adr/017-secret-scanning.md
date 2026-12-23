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

### Verification of the cassette allowlist (2026-12-22)

Run in a throwaway git repository outside the project (the test secrets were never written to
this repository), with this repository's `.gitleaks.toml`, gitleaks v8.30.1 from the
pre-commit cache. Three files: (a) a random fake AWS access key in
`evaluation/cassettes/fake-aws.jsonl`; (b) a random 64-hex value assigned to `api_key` in
`src/settings.py`; (c) a real line of our qwen3 cassette in `evaluation/cassettes/real.jsonl`.

| Scan | (a) AWS key in a cassette | (b) 64-hex in source | (c) real cassette key |
|---|---|---|---|
| Hook mode (`git --pre-commit --staged`), `condition = "AND"` | detected (`aws-access-token`) | detected (`generic-api-key`) | not reported |
| CI mode (`git`, history), `condition = "AND"` | detected | detected | not reported |
| CI mode, `condition` line removed (default OR) | **missed** | **missed** | not reported |

With the default OR, the path alone silences every finding in cassette files and the hex
regex alone silences every 64-hex value in the repository: the `AND` line is what keeps the
allowlist narrow. Do not remove it; re-run this check after any change to the allowlist.
