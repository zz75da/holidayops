# Branch protection for `main`

The owner applies these rules (repository settings are outside what automation may change).
They make the merge-readiness gates binding: nothing reaches `main` without them.

## Rules

| Rule | Setting |
|---|---|
| Pull request required | yes; **1 approving review**; dismiss stale approvals when new commits are pushed; conversations resolved |
| Required status checks | strict (branch up to date with `main` before merging), the list below |
| Force pushes | **blocked** |
| Deletions | **blocked** |
| Linear history | **required** (squash or rebase merges only) |
| Signed commits | optional (not required today) |
| Applies to administrators | yes |

## Required status checks

Names exactly as GitHub shows them (job names):

| Check | Workflow | Why |
|---|---|---|
| `Secret scan (gitleaks)` | CI | no secret in history |
| `Dependency audit, SAST, pinned lock` | CI | pip-audit, bandit, lock and pins |
| `Licenses (runtime dependencies vs policy)` | CI | license policy |
| `Maintainability (complexity, MI, dead code, duplicates, layering)` | CI | xenon (no block worse than C), maintainability index, vulture, duplicate code, import-linter contracts |
| `Dockerfile lint (hadolint)` | CI | Dockerfile hygiene |
| `Dependency review (pull requests)` | CI | new vulnerable dependencies (needs the dependency graph enabled) |
| `Lint and types` | CI | ruff, mypy strict, readiness rubrics, OpenAPI contract |
| `Tests (unit + integration on PostgreSQL 16)` | CI | full suite, coverage gates |
| `E2E (browser, all roles, on PostgreSQL 16)` | CI | **E2E is required** (owner decision of 23 December 2026) |
| `Build images` | CI | images build |
| `CodeQL (Python)` | CodeQL | code scanning |

The deep gates (mutation testing, Trivy + SBOM, performance smoke and 50-user load test,
Lighthouse CI, ZAP baseline + API scan) are not a per-PR check:
they run nightly and on demand (`pre-merge`), and the PR checklist plus
`tasks.ps1 merge-ready` require a green run within 24 hours before a phase is merged.

## Before applying

1. Enable **Settings → Code security → Dependency graph** (the dependency-review check
   fails until it is on). Optionally enable Dependabot security updates.
2. Make sure each check above has run at least once on a PR, otherwise GitHub cannot offer
   it in the list.

## Command (run it yourself)

Uses the classic branch-protection API with `gh`; run from the repository root:

```bash
gh api -X PUT repos/zz75da/holidayops/branches/main/protection \
  -H "Accept: application/vnd.github+json" --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "checks": [
      {"context": "Secret scan (gitleaks)"},
      {"context": "Dependency audit, SAST, pinned lock"},
      {"context": "Licenses (runtime dependencies vs policy)"},
      {"context": "Maintainability (complexity, MI, dead code, duplicates, layering)"},
      {"context": "Dockerfile lint (hadolint)"},
      {"context": "Dependency review (pull requests)"},
      {"context": "Lint and types"},
      {"context": "Tests (unit + integration on PostgreSQL 16)"},
      {"context": "E2E (browser, all roles, on PostgreSQL 16)"},
      {"context": "Build images"},
      {"context": "CodeQL (Python)"}
    ]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true
  },
  "required_conversation_resolution": true,
  "required_linear_history": true,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "restrictions": null
}
JSON
```

Check the result with `gh api repos/zz75da/holidayops/branches/main/protection`.
A solo owner cannot approve their own PR: with one required review, either add a
collaborator or set `required_approving_review_count` to 0 and rely on the checks.
