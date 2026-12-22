# HolidayOps tasks for Linux/macOS/CI. Windows: use .\tasks.ps1 (same task names).
# `make help` lists the tasks.
SHELL := /bin/bash
COMPOSE := docker compose --env-file .env -f docker-compose.yml
TEST_COMPOSE := docker compose -f docker-compose.test.yml
PROFILES ?= core
ALL_PROFILES := --profile core --profile ai --profile data --profile mocks

.PHONY: help init-env keys install up down ps logs seed test-db test-db-down test test-unit \
        lint format typecheck check secrets-scan zoho-auth zoho-check clean disk gen-emails review-sheet \
        bench-llm demo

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

demo:
	@echo "demo arrives in phase 4"
