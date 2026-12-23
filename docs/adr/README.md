# Architecture decision records

| # | Decision | Status |
|---|---|---|
| 001 | [uv workspace monorepo](001-uv-workspace-monorepo.md) | Accepted (phase 1) |
| 002 | [One PostgreSQL instance, several databases](002-single-postgresql-instance.md) | Accepted (phase 1) |
| 003 | [Least-privilege database roles](003-database-roles.md) | Accepted (phase 1) |
| 004 | [Django: own schema, read-only business models](004-django-backoffice-read-only.md) | Accepted (phase 1) |
| 005 | [RS256 JWT from Django to FastAPI](005-jwt-rs256.md) | Accepted (phase 1) |
| 006 | [Scoped API keys for service accounts](006-service-account-api-keys.md) | Accepted (phase 1) |
| 007 | [Provider-agnostic LLM client; model chosen by benchmark](007-llm-client-and-model-choice.md) | Accepted (phase 1), implemented in phase 2 |
| 008 | [Quote alignment for extracted fields (LangExtract-style)](008-quote-alignment.md) | Accepted (phase 1), implemented in phase 2 |
| 009 | [Decimal money and explainable quote lines](009-money-and-explainability.md) | Accepted (phase 1), implemented in phase 3 |
| 010 | [Reconciliation: exact in SQL, fuzzy in Python, never auto-merged](010-reconciliation-exact-vs-fuzzy.md) | Accepted (phase 1), implemented in phases 4-5 |
| 011 | [Airflow 3 `standalone` in one container (local only)](011-airflow-standalone.md) | Accepted (phase 1), implemented in phase 4 |
| 012 | [Rate-card extraction: pdfplumber -> Docling -> LLM](012-rate-card-extraction-tiers.md) | Accepted (phase 1), implemented in phase 3 |
| 013 | [FX rates: open.er-api, then Frankfurter v2, then a local file](013-fx-rate-sources.md) | Accepted (phase 1), implemented in phase 4 |
| 014 | [Zoho CRM (EU) real client plus a local mock](014-zoho-crm-with-mock.md) | Accepted (phase 1); OAuth scripts in phase 1, sync in phase 4 |
| 015 | [`tasks.ps1` and `Makefile` with the same task names](015-task-runner.md) | Accepted (phase 1) |
| 016 | [Health data access: time-bound, flag-only, isolated storage](016-health-data-access.md) | Accepted (phase 1) |
| 017 | [Secret scanning with gitleaks](017-secret-scanning.md) | Accepted (phase 1) |
| 018 | [Native Windows Ollama instead of the Docker container](018-native-windows-ollama.md) | Accepted (phase 2) |
| 019 | [Prompt-injection guard outside the model (R015)](019-prompt-injection-guard.md) | Accepted (phase 2) |
| 020 | [Impact containment and consistency rules (R016-R019)](020-impact-containment-and-consistency-rules.md) | Accepted (phase 2) |
| 021 | [Allergen and diet enrichment after extraction (R020, R021)](021-allergen-and-diet-enrichment.md) | Accepted (phase 2) |
| 022 | [Retention of health and diet data (storage limitation)](022-health-data-retention.md) | Accepted (phase 2) |
| 023 | [Column-level encryption of health and diet data at rest](023-health-data-encryption-at-rest.md) | **Proposed**: awaiting the owner's decision |
| 024 | [URL versioning of the business API (`/v1`)](024-api-versioning.md) | Accepted (phase 2) |
| 025 | [A dossier reference counts only when it is recognised (R022)](025-dossier-reference-recognition.md) | Accepted (phase 2) |
| 026 | [One canonical email text for every quote offset](026-canonical-email-text.md) | Accepted (phase 2) |
| 027 | [Local experiment tracking (MLflow, Trackio) and owner-run publishing](027-experiment-tracking.md) | Accepted (phase 2, runs provisional) |
