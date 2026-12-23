## What and why

<!-- One paragraph: the change, the reason, the phase it belongs to. -->

## Merge checklist

- [ ] **Gates green**: CI (lint, types, tests on PostgreSQL incl. query counts and fault
      tests, E2E, licenses, maintainability, hadolint, OpenAPI contract, dependency review,
      images) and CodeQL on the last commit
- [ ] **Deep gates** green within the last 24 h (nightly or the `pre-merge` run of
      "Deep gates": mutation score, Trivy + SBOM, performance smoke + load test vs
      [budgets](../docs/readiness/performance-budget.md), Lighthouse CI, ZAP)
- [ ] **Readiness report**: `.\tasks.ps1 merge-ready` says READY;
      [docs/merge-readiness.md](../docs/merge-readiness.md) committed for this commit
- [ ] **ADRs** written or updated for every decision; **validation log**
      ([docs/ai-validation-log.md](../docs/ai-validation-log.md)) has an entry for each
      correction of generated code
- [ ] **Schema changes**: new queries checked with `python -m infra.load.explain_top`
      ([explain-top5.md](../docs/readiness/explain-top5.md)); indexes by Alembic migration
- [ ] **API contract**: `docs/api/openapi.json` regenerated; breaking changes have a new
      version and a "Breaking" entry in `docs/api/CHANGELOG.md`
- [ ] **Owner's manual UI review** done on the Requests screen and dashboards (synthetic data)
- [ ] **No unexplained provisional metrics**: every benchmark number in the diff says which
      split, prompt version and model digest it comes from, and is marked provisional until the
      gold labels are reviewed
- [ ] No secret, no real personal data, no Enron or other real email text in the diff

## Notes for the reviewer

<!-- Risks, follow-ups, anything the gates cannot see. -->
