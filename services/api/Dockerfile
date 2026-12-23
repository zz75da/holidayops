# syntax=docker/dockerfile:1.7
# FastAPI business API. Build context: repository root.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /src
# Dependencies first (cached layer), then the workspace sources.
COPY pyproject.toml uv.lock ./
COPY packages/holidayops_core/pyproject.toml packages/holidayops_core/
COPY services/api/pyproject.toml services/api/
COPY services/backoffice/pyproject.toml services/backoffice/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package holidayops-api --no-install-workspace
COPY packages/holidayops_core packages/holidayops_core
COPY services/api services/api
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package holidayops-api --no-editable

FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --uid 10001 --home /app app
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY services/api/alembic.ini services/api/alembic.ini
COPY services/api/alembic services/api/alembic
COPY services/api/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
USER app
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/usr/local/bin/docker-entrypoint.sh"]
