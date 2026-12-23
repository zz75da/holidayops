# HolidayOps tasks for Linux/macOS/CI. Windows: use .\tasks.ps1 (same task names).
# `make help` lists the tasks.
SHELL := /bin/bash
COMPOSE := docker compose --env-file .env -f docker-compose.yml
TEST_COMPOSE := docker compose -f docker-compose.test.yml
PROFILES ?= core
ALL_PROFILES := --profile core --profile ai --profile data --profile mocks
# Local tracking tools, isolated and pinned outside uv.lock (ADR 027; same pins as tasks.ps1).
MLFLOW_TOOL := mlflow==3.19.0
TRACKIO_TOOL := trackio==0.47.1
HF_HUB_TOOL := huggingface-hub==2.8.0

.PHONY: help init-env keys install up down ps logs seed demo-requests test-db test-db-down test test-unit e2e \
        lint format typecheck check secrets-scan zoho-auth zoho-check clean disk gen-emails review-sheet \
        bench-llm demo merge-ready load-test tracking-sync champion tracking-compare mlflow-ui \
        publish-dashboard publish-eval-dataset

help:
	@echo "init-env keys install | up [PROFILES='core ai'] down ps logs seed"
	@echo "test-db test-db-down test test-unit lint format typecheck check secrets-scan"
	@echo "gen-emails review-sheet | zoho-auth zoho-check (need pwsh) | clean disk"
	@echo "bench-llm [ARGS='bench --limit 10'] | later: demo (phase 4)"

init-env:  ## Same behaviour as tasks.ps1 (PowerShell 7 is cross-platform)
	pwsh -NoProfile -File tasks.ps1 init-env

keys:
	uv run --package holidayops-core python -m holidayops_core.auth.keygen secrets

install:
	uv sync --all-packages
	uv run pre-commit install

up:
	$(COMPOSE) $(foreach p,$(PROFILES),--profile $(p)) up -d --build --wait

down:
	$(COMPOSE) $(ALL_PROFILES) down

ps:
	$(COMPOSE) $(ALL_PROFILES) ps

logs:
	$(COMPOSE) $(ALL_PROFILES) logs -f --tail 200

seed:
	$(COMPOSE) --profile core exec api holidayops-api seed
	$(COMPOSE) --profile core exec backoffice django-admin seed_users

demo-requests:  ## 8 demo requests from recorded model answers (after seed; idempotent)
	$(COMPOSE) --profile core exec api holidayops-api demo-requests

purge-health:  ## Purge health and diet data N days after departure (ADR 022)
	$(COMPOSE) --profile core exec api holidayops-api purge-health $(ARGS)

test-db:
	$(TEST_COMPOSE) up -d --wait

test-db-down:
	$(TEST_COMPOSE) down --volumes

test:
	uv run pytest --cov --cov-report=term-missing:skip-covered

test-unit:
	uv run pytest -m "not integration"

e2e:  ## Browser E2E suite on a fresh test database (stopped afterwards); writes docs/e2e-report.md
	$(TEST_COMPOSE) down --volumes
	$(TEST_COMPOSE) up -d --wait
	HOLIDAYOPS_E2E=1 HOLIDAYOPS_E2E_REPORT=1 uv run --frozen --group e2e pytest \
		services/backoffice/backoffice_tests/e2e -p no:cacheprovider --browser chromium \
		--output test-results --screenshot only-on-failure --tracing retain-on-failure; \
		status=$$?; $(TEST_COMPOSE) down --volumes; exit $$status

merge-ready:  ## Local fast gates + CI/deep gates via gh -> docs/merge-readiness.md
	uv run --frozen python infra/readiness/merge_ready.py

load-test:  ## 50 Locust users vs the API on the test DB (run test-db first)
	uv run --frozen python -m infra.load.run_load

tracking-sync:  ## Log benchmark reports to local MLflow + Trackio (ADR 027)
	uv run --frozen --group tracking --with $(TRACKIO_TOOL) python -m holidayops_core.evaluation.tracking sync

champion:  ## Register qwen3 (prompt .6) as email-extraction@champion
	uv run --frozen --group tracking python -m holidayops_core.evaluation.tracking champion

tracking-compare:  ## Comparison table from MLflow (ARGS="--prefix evaluation/reports/model-comparison/")
	uv run --frozen --group tracking python -m holidayops_core.evaluation.tracking compare $(ARGS)

mlflow-ui:  ## MLflow UI on http://127.0.0.1:5000
	MLFLOW_DISABLE_TELEMETRY=true MLFLOW_DISABLE_AGENT_HINT=1 DO_NOT_TRACK=1 uvx --from $(MLFLOW_TOOL) mlflow ui --backend-store-uri sqlite:///.mlflow/mlflow.db --default-artifact-root ./.mlflow/artifacts --host 127.0.0.1 --port 5000

publish-dashboard:  ## Owner only: Trackio -> private HF Space (ARGS=--dry-run)
	uv run --frozen --group tracking --with $(TRACKIO_TOOL) python -m holidayops_core.evaluation.hf_publish dashboard $(ARGS)

publish-eval-dataset:  ## Owner only: synthetic eval sets -> private HF dataset (ARGS=--dry-run)
	uv run --frozen --group tracking --with $(HF_HUB_TOOL) python -m holidayops_core.evaluation.hf_publish eval-dataset $(ARGS)

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy packages/holidayops_core/src services/api/src services/backoffice/src

check: lint typecheck test

secrets-scan:
	uv run pre-commit run gitleaks --all-files

zoho-auth:
	pwsh -NoProfile -File tasks.ps1 zoho-auth

zoho-check:
	pwsh -NoProfile -File tasks.ps1 zoho-check

clean:
	-$(COMPOSE) $(ALL_PROFILES) down --volumes --rmi local --remove-orphans
	-$(TEST_COMPOSE) down --volumes --remove-orphans
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage services/backoffice/staticfiles

disk:
	docker system df

gen-emails:
	uv run python -m holidayops_core.synthetic emails

review-sheet:
	uv run python -m holidayops_core.synthetic review-sheet

# Heavy step; on Windows prefer `.\tasks.ps1 bench-llm` (memory readings before/after).
bench-llm:
	uv run python -m holidayops_core.evaluation $(or $(ARGS),bench)
	-uv run --frozen --group tracking --with $(TRACKIO_TOOL) python -m holidayops_core.evaluation.tracking sync  # optional (ADR 027)

demo:
	@echo "demo arrives in phase 4"
