# Autonomous run 3 — brief

Up to 8 hours, no questions to me. Read this whole file before starting. When a decision is needed, take the most reasonable, conservative option, record it in docs/autonomous-run-log.md (timestamp, decision, alternatives, reason) and continue. Add a progress line at least every hour. If any part of this brief looks truncated or ambiguous, apply the safest interpretation and log it; do not stop the run for it.

## Answers to your last report

1. Schema v6: approved as a proposal only. Mark docs/proposals/schema-v6.md as "Accepted, scheduled after v1.0". No work on prompt .7 in this run. Order: v1.0 freeze -> test split scored once (only when I authorise it) -> then v6/.7 with a full re-benchmark.
2. Quote offsets relative to "Subject:" + body: agreed, but make it explicit. One versioned function (e.g. `canonical_email_text`) builds the text used by the extraction worker, the demo loader, the evaluation and the UI highlighting. Add tests proving offsets align on every path (worker -> DB -> UI highlight). Record it in an ADR.
3. E2E as a required check: yes. Put it in the branch-protection document (package 1); I will apply the setting myself.
4. The rest of package 2 is package 1 below.

## Hard limits (never cross; if a task needs it, skip the task and log why)

- No merge, no push to main, no force-push, no history rewrite, no change to repository settings (branch protection, secrets, rulesets). You MAY push phase-2/emails-ai after each completed package when local checks pass.
- Never touch files outside the repository. Never edit .wslconfig, the page file, services or system settings. You may start/stop Docker Desktop (`docker desktop stop` works) and run `wsl --shutdown`; stop Docker and shut WSL down whenever Docker is not needed, and always before model runs.
- Ollama: downloads allowed only in package 4, for the candidate models listed there. You may remove only models downloaded in this run that do not qualify. Never remove qwen3:4b-instruct-2507, qwen3:8b, phi4-mini or gemma4:e2b.
- No paid service, no account creation, no token creation. Never publish anything to Hugging Face or elsewhere during this run: publishing commands are built and tested with dry-runs only; I launch them myself.
- Network: Hugging Face, GitHub, PyPI, Ollama registry, official docs only.
- Never commit secrets or real personal data (Enron and any real emails stay local).
- Never delete or weaken tests, never lower a threshold, never skip CI checks, no `# type: ignore`/`noqa` without a written reason.
- Prompt .6, frozen fixtures and schema stay unchanged. Never tune on test, OOD, adversarial, holdout or external sets. Never run or log the 120-email test split. Never open evaluation/datasets/adversarial_holdout.json. Do not touch my untracked comments file (evaluation/review_sheet_coomment.csv).
- Docker cleanup: only the project's own build cache and images (filter by the Compose project label). Never prune images, volumes or caches that belong to other projects.

## Controls

- Every heavy step goes through tasks.ps1 (memory check, abort on exit code 2). If the guard trips: wait 2 min, clear the Docker VM cache or `wsl --shutdown` if Docker is not needed, retry; after 3 failures skip the step and log it.
- Stop downloads if free space on C: drops below 25 GB.
- Each package ends with ruff, mypy strict, unit tests, integration tests when the database was touched, coverage >= 90% on the core package, a commit, and a validation-log entry for any correction of your own work.
- Time-box each package; if it runs over by 50%, keep what is solid, document what is left, move on. If a check cannot be fixed within 30 min, revert that package's uncommitted changes, log it, continue.
- Keep CI fast gates under 15 minutes; report each job's duration.

## Package 0 — Decisions above (budget 45 min)

- Canonical email text function + ADR + offset-alignment tests (worker, demo loader, evaluation, UI).
- Update schema-v6 proposal status.

## Package 1 — Merge-readiness gate, remaining part (budget 3 h)

Already done: Schemathesis contract test, migrations round trip and `alembic check`. Remaining:

Fast gates on every PR, all required:
- Security: pip-audit (already), bandit (justified exclusions only), CodeQL for Python via GitHub code scanning workflow, GitHub dependency-review action on PRs, hadolint on Dockerfiles.
- Licenses: pip-licenses report and a documented license policy; fail on licenses incompatible with the project license.
- The committed OpenAPI document must match the generated one (breaking changes need an explicit version note).

Deep gates (nightly + workflow_dispatch "pre-merge"; must be green within 24 h before merging a phase):
- Mutation testing (mutmut) on critical modules only: rules engine, permissions, pricing, quote alignment, health filter, enrichment. Target >= 70%; surviving mutants listed with a decision (test added, or accepted with reason).
- Trivy on built images (fail on HIGH/CRITICAL with a fix available); CycloneDX SBOM as a CI artifact.
- OpenSSF Scorecard action (public repo), results to the Security tab, README badge. Fix cheap items: actions pinned by SHA, minimal token permissions, Dependabot config. Document the rest.
- Performance smoke: 50 concurrent requests on main /v1 read endpoints; record p95 and error rate; fail on any 5xx. (Package 2 extends this into a real load test.)

Readiness rubrics (generated with evidence links, not hand-written claims):
- docs/readiness/ml-test-score.md: Google's ML Test Score (data, model, infrastructure, monitoring; 28 tests) adapted to this LLM extraction system. Per item: applicable or not (reason), status, evidence, score. Final score = minimum of the four section scores. Honest about monitoring gaps.
- docs/readiness/asvs-l1.md: relevant OWASP ASVS 5.0 Level 1 requirements. Per item: status, evidence (automated test where possible), gap. Add tests for uncovered testable L1 items.
- Link both to docs/security/owasp-llm-top10.md and the threat model.

One command and one report:
- `tasks.ps1 merge-ready`: runs the fast gates locally, reads deep-gate results from the latest CI run via gh, writes docs/merge-readiness.md: pass/fail per gate, ML Test Score, ASVS L1 coverage, open risks, verdict READY / NOT READY with blocking items.
- .github/pull_request_template.md with the checklist: gates green, readiness report, ADRs and validation log updated, owner's manual UI review done, no unexplained provisional metrics.
- docs/readiness/branch-protection.md: exact rules for main (required checks including E2E, required review, no force-push, linear history) and the gh command I can run myself.

Gate quality:
- Prove 3 gates block: a temporary 500 in an endpoint (Schemathesis), a removed permission check (E2E/permission tests), a known-vulnerable pinned dependency (pip-audit). Show the failure, revert, record in the validation log.

## Package 2 — Quality gaps vs ISO/IEC 25010:2023 and OWASP Top 10:2025 (budget 2 h)

Maintainability:
- radon/xenon: fail on functions graded worse than C in core and API; report the maintainability index.
- Duplicate-code detection (pylint duplicate-code or jscpd) and vulture (dead code, whitelist for framework entry points). Fix real findings; justify accepted ones.
- Confirm import-linter architecture contracts run in CI (core must not import api, backoffice or worker).

Performance:
- docs/readiness/performance-budget.md with explicit targets: API p95 < 300 ms on main /v1 reads, < 800 ms on writes; back-office pages LCP < 2.5 s locally; extraction worker latency and memory per email (from the benchmark).
- Locust load test (nightly/pre-merge): ramp to 50 users on the core stack under the memory guard; record p50/p95/p99, error rate, throughput; fail on missed budgets or any 5xx.
- SQL: assert query counts on the main endpoints (detect N+1); EXPLAIN on the 5 heaviest queries; add missing indexes through a migration if needed.
- Lighthouse CI on the request list and request detail pages (performance, accessibility, best practices), thresholds documented.

Reliability (also OWASP A10:2025):
- Fault tests: database unavailable -> API answers 503 with a clean error and recovers; Ollama unavailable -> emails stay queued and are retried, no data loss; malformed or oversized email -> visible error, never a crash. No stack trace or internal detail in any error response.

Security:
- docs/security/owasp-top10-2025.md mapping A01-A10 to existing controls and tests, highlighting A03 (software supply chain) and A10.
- OWASP ZAP baseline scan (Docker image) against the running back-office and API in the nightly/pre-merge workflow; fail on high-risk alerts; document accepted ones.
- SECURITY.md (vulnerability disclosure policy).
- docs/security/dpia-lite.md: short GDPR data protection impact assessment for health and religious-diet data (purpose, minimisation, access, retention, risks, measures, residual risk).

Add every new gate to `tasks.ps1 merge-ready`, docs/merge-readiness.md and the PR template. Prove at least one new gate blocks (temporary defect, failure shown, revert, logged).

## Package 3 — Experiment tracking: MLflow local + Trackio + Hugging Face publishing (budget 1.5 h)

MLflow (source of truth, local):
- Optional dependency group; SQLite backend store and gitignored artifact store; `tasks.ps1 mlflow-ui` on localhost:5000 (no Docker).
- `bench-llm` logs one run per (model, split):
  - params: model name and digest, prompt version, schema version, fixture version and content hash, num_ctx, temperature, reload-every, filter and rules versions, code commit SHA;
  - metrics: field accuracy overall / per field / per language with CI bounds, health and allergy recall, false positives before/after filter, omission vs hallucination counts, invalid-JSON and failure rates, latency p50/p95, tokens/s, GPU share, peak RAM;
  - artifacts: Markdown report, calibration plot, error analysis, category confusion table;
  - tags: split type (dev/OOD/adversarial/external), "provisional" while gold labels are not reviewed by me.
- Backfill every existing benchmark (qwen3, phi4-mini, gemma4:e2b smoke test, external sets) offline from cassettes and reports, without any model call. The test split is never logged until I authorise scoring it.
- Model registry: register the extraction configuration (model + digest + prompt .6 + schema + rules version) as "email-extraction", alias "champion" = qwen3. Document how a challenger is promoted (selection rule, required gates).

Trackio + Hugging Face (built and dry-run tested only, never published in this run):
- Also log each benchmark run to a local Trackio project.
- `tasks.ps1 publish-dashboard`: syncs the Trackio project to the Space named in HF_TRACKIO_SPACE.
- `tasks.ps1 publish-eval-dataset`: pushes the frozen synthetic fixtures (dev, validation, OOD, adversarial; NOT test gold labels until scored; NOT the holdout) and aggregate benchmark results to HF_DATASET_REPO, with a dataset card: synthetic origin, fictional domain, license, versions, intended use, known limits.
- Both commands support `--dry-run` (list exactly what would be uploaded) and refuse to run if HF_TOKEN is missing. Never upload Enron data, real email text, or anything from datasets whose license forbids redistribution (aggregates only, with attribution).
- Read HF_TOKEN, HF_TRACKIO_SPACE and HF_DATASET_REPO from .env only. Never print the token. If Trackio needs its own logs dataset, it may create it (the token allows creating repos it then manages).
- ADR + README section (dashboard link added after I publish).

## Package 4 — Wider model comparison (budget 1.5 h, heavy steps, one model at a time)

- Find small models that fit in 4 GB VRAM at Q4 and are available through Ollama. Priority: an extraction-specialised model (e.g. NuExtract, if an Ollama-compatible build exists and its license allows our use), then qwen3:1.7b and llama3.2:3b. Check each license.
- For each: download, 10-email smoke test under prompt .6, log to MLflow (and Trackio locally), then remove the model if it does not qualify. Full dev + OOD run only if within 5 points of qwen3 on the smoke test.
- Report the comparison table from MLflow. Do not change the champion.

## Package 5 — README screenshots (remaining time)

- After `wsl --shutdown`, start only the core stack, reuse the E2E captures or take Playwright screenshots of: request validation, R015 clearance, pending guest confirmation, permission-denied view, MLflow comparison view. Synthetic data only. Stop everything after.

## End of run

Write docs/autonomous-run-report.md: per package what was done, decisions taken without me, deviations, failures and skipped steps with reasons, the merge-readiness verdict and blocking items, CI status (including the pre-merge workflow), open questions, next steps. Update the draft PR checklist. Push the branch (no merge).

Docker disk report: show `docker system df`, prune only this project's build cache and images (Compose project label), report the space reclaimed, and write the exact diskpart steps for me to compact C:\Users\zobir\AppData\Local\Docker\wsl\disk\docker_data.vhdx myself as administrator.

Leave nothing running: no model loaded, test database and stack stopped, Docker Desktop stopped (`docker desktop stop`), `wsl --shutdown`, final memory reading.
