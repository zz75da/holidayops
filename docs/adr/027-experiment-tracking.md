# ADR 027: Local experiment tracking (MLflow, Trackio) and owner-run publishing

**Status:** Accepted (phase 2, autonomous run 3, package 3, 23 December 2026). Runs are
tagged `provisional` until the owner reviews this setup. **Amended 23 December 2026**
(owner decision): the tracking tools leave the project lock; see "Amendment" below.

## Context

Benchmark results live in `evaluation/reports/**/bench-llm*.json` and the Markdown reports
built from them. They are versioned with the code, but comparing runs across prompt versions,
schemas and models means opening files one by one. There was no record of which model
configuration is "the one in production" other than prose in the model card.

Constraints: local-first and free (no hosted tracking server, no account), nothing leaves the
machine without the owner, the test split is never run or logged, and real or external emails
are never published.

## Decision

1. **The JSON reports stay the source of truth.** `holidayops_core.evaluation.tracking_runs`
   maps each report to **one run per (model, split)**, external sets included
   (`external-negatives.json`, `external-attacks.json`: tasksource, Enron, LLMail-Inject,
   BIPIA, Bitext; aggregates only, Enron tagged `local_only`). The mapping is pure and tested
   without MLflow (fakes injected).
   - **Params:** model and Ollama digest, prompt version, split, report path, the commit that
     last wrote the report, winner. When the report's prompt version is the current one, also
     the code facts it depends on: dataset version and fixture hashes, prompt + schema
     fingerprint, `num_ctx`, temperature, seed, reload-every (harness default), allergen
     taxonomy version, canonical text version, SHA-256 of the rules engine and of the health
     filter (there is no separate rules or schema version constant; the fingerprint and
     hashes pin them). Older reports get only the commit, which pins every version, rather
     than today's values.
   - **Metrics:** every numeric summary field (field accuracy, per field, per language,
     grounding, health and allergy recall, false positives and items set aside by the
     filter, invalid JSON and failure rates, latency p50/p95, attack counters), VRAM and GPU
     share, memory minimum (peak use). From `final-benchmark.json`, when it measured the same
     run (same field accuracy to 4 decimals): bootstrap intervals (`*_ci_low/_high`) and error
     types (omission, hallucination, wrong, failed). Tokens per second are not recorded by
     the harness (gap).
   - **Artifacts:** the report JSON and Markdown; with a matching final report, also
     `final-benchmark.md` (error analysis, confusion), `calibration.svg`, `error-analysis.md`.
   - **Tags:** `provisional=true`, `test_split=never`, `split`, `split_type`
     (dev/ood/adversarial/external), report path and SHA-256.
2. **MLflow, local:** SQLite store `.mlflow/mlflow.db`, artifacts in `.mlflow/artifacts/`
   (both gitignored, rebuilt by `tracking-sync`). Experiment `email-extraction-bench`. Each run
   carries its report files as artifacts. `tracking-sync` is idempotent: a run is identified
   by report path + report SHA-256 + model + split, so re-running logs only new or changed
   reports. `tracking-compare --prefix <folder>` reads runs back from MLflow as a Markdown
   table (used for the model comparison of run 3).
   `bench-llm` runs `tracking-sync` after each benchmark; a tracking failure only warns.
3. **Registry:** registered model `email-extraction`. A version is an extraction
   *configuration* (Ollama tag and digest, prompt version and schema fingerprint, rules and
   filter hashes, taxonomy and dataset versions, `num_ctx`, temperature, report and commit of
   the dev run that measured it), stored as `model-config/config.json`; there are no weights to version, Ollama holds them. The alias
   `champion` points at qwen3 4B instruct 2507 Q4_K_M under prompt `.6`
   (`prompt-v6/qwen3-live/bench-llm.json`), the model in production (ADR 007, model card).
4. **Challenger promotion (human decision, never automatic):** a candidate passes the
   10-email smoke under the frozen prompt, then the full dev + OOD run if it is within
   5 points of the champion. It is registered as a new version with the alias `challenger`.
   It becomes `champion` only when the owner has read the final report (bootstrap intervals,
   allergy recall, latency, VRAM) and moves the alias by hand
   (`MlflowClient().set_registered_model_alias("email-extraction", "champion", "<v>")`),
   together with `OLLAMA_MODEL` in `.env.example`, the model card and a validation-log entry.
   No code path moves `champion`.
5. **Trackio, local:** the same runs go to the Trackio project
   `holidayops-email-extraction` in `.trackio/` (gitignored). `TRACKIO_DIR` and `HF_HOME` are
   pointed into the repository before Trackio is imported, so nothing is written under the
   user profile. `trackio-ui` serves it on 127.0.0.1.
6. **Telemetry off:** `MLFLOW_DISABLE_TELEMETRY`, `DO_NOT_TRACK`, `HF_HUB_DISABLE_TELEMETRY`
   and `GRADIO_ANALYTICS_ENABLED=False` are set before any of these libraries is imported.
7. **Publishing is owner-run.** `publish-dashboard` (Trackio → a private HF Space) and
   `publish-eval-dataset` (→ a private HF dataset) read `HF_TOKEN`, `HF_TRACKIO_SPACE` and
   `HF_DATASET_REPO` from `.env` only, refuse to start without the token or the target (also
   with `--dry-run`), never print the token, and create private repositories. `--dry-run`
   builds and checks everything (the dataset is staged in `.hf-staging/`) and sends nothing.
8. **Published dataset content:** dev and validation splits, OOD and adversarial sets of the
   frozen synthetic fixtures (checked against the manifest), and `results/benchmarks.json`:
   aggregate metrics per run (no text; external sets with attribution; Enron left out). The
   card covers origin, fictional domain, versions and hashes, intended use, what is not
   included, known limits, licence and attribution. `--dry-run` lists every file and its size. Never: the test split, the
   adversarial hold-out (refused by path before it is opened), any external set (tasksource,
   LLMail-Inject, BIPIA, Bitext) and never the Enron sample. The dataset card says the licence
   is CC BY 4.0 (owner decision, 23 December 2026; see the license policy).
9. **Optional dependency group `tracking`** (since the amendment: `mlflow-skinny` plus the
   SQLAlchemy and Alembic its SQLite store needs): CI installs only the dev group, so the fast
   gates do not grow; the tests use fakes. pip-audit still audits the group.

## Consequences

- Runs can be compared in the MLflow UI (`tasks.ps1 mlflow-ui`, port 5000) and in Trackio.
  `evaluation/tools/mlflow_screenshot.py` starts the local server, captures the comparison view of
  the screened models (docs/screenshots/mlflow-model-comparison.png) and stops the server tree.
- The local store is disposable: deleting `.mlflow/` and `.trackio/` and running
  `tracking-sync` + `champion` rebuilds it from the committed reports.
- Metrics are the report's numbers, not recomputed: a wrong report stays wrong in MLflow
  until the report is fixed and re-synced (the SHA changes, a new run is logged).
- MLflow's SQLite store is single-user; a shared server would be a new decision.

## Amendment (23 December 2026): tools outside the project lock

**Why.** With the dependency graph enabled, GitHub dependency review failed PR #2 on two
packages that only the `tracking` group pulled: **orjson 3.13.0** (from Trackio; one critical,
two high, one moderate advisory) and **pillow 13.0.0** (from the full `mlflow` via matplotlib,
and from Trackio; one moderate advisory). Neither has a fixed release ("unfixed upstream as of
3.13.0"; Pillow 13.0.0 is the latest release). pip-audit had not seen them because its export
skipped every non-default group (ai-validation-log #72). Waiving the advisories in the gates
was rejected: the gates stay strict with zero exceptions.

**Decision.**

- The project lock keeps only the **`mlflow-skinny`** client (no orjson, pillow, matplotlib or
  graphene in its tree, checked with `uv tree`). It reads and writes the same SQLite store, so
  `tracking-sync`, `champion` and `tracking-compare` and the bench-llm post-step keep working
  (verified: 25 runs found already logged, the champion alias resolves to version 1).
- The **MLflow UI/server** (full `mlflow`) and **Trackio** run as **isolated, pinned tools**
  outside `uv.lock`: `uvx --from mlflow==3.19.0 mlflow ui|server` and
  `uv run --group tracking --with trackio==0.47.1 ...` (`--with huggingface-hub==2.8.0` for the
  dataset publish). The pins live in `holidayops_core.evaluation.tracking`
  (`MLFLOW_UI_TOOL`, `OVERLAYS`), `tasks.ps1` and the Makefile; a unit test keeps them equal
  and checks that neither tool runs from the project environment again.
- They are local developer tools: never installed in CI or an image, bound to 127.0.0.1, fed
  only the project's own report files.

**Consequences.**

- Dependency review and pip-audit pass with no exception; a unit test fails if `mlflow` or
  `trackio` comes back into the `tracking` group.
- The known advisories now affect only the owner's machine while the tools run. Dependabot
  and pip-audit cannot see tools outside the lock, so `docs/readiness/open-risks.toml` carries
  a dated entry (`review_by`): from that date `merge-ready` reports it as blocking until
  someone checks the orjson and pillow advisories and bumps the pins or moves the date.
- Pins cover the tool's version only, not its transitive dependencies (`uvx` resolves them at
  install time, without hashes). Acceptable for a local tool; not acceptable for anything that
  ships.

## Alternatives considered

- **MLflow only:** enough locally, but Trackio gives a free, static dashboard the owner can
  publish to a Space without running a server.
- **Dated exceptions in dependency review and pip-audit** (amendment): would keep a critical
  advisory in the lock behind a waiver; rejected.
- **Dropping Trackio or the whole tracking group** (amendment): removes the vulnerable code but
  also the dashboard and the MLflow UI; isolation keeps both without shipping them.
- **Weights & Biases / hosted MLflow:** accounts and, past free tiers, cost; rejected.
- **Logging pyfunc models:** nothing to load (the model is served by Ollama); a JSON model
  configuration is honest and small.
