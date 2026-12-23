# syntax=docker/dockerfile:1.7
# Django back-office. Build context: repository root.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY packages/holidayops_core/pyproject.toml packages/holidayops_core/
COPY services/api/pyproject.toml services/api/
COPY services/backoffice/pyproject.toml services/backoffice/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package holidayops-backoffice --no-install-workspace
COPY packages/holidayops_core packages/holidayops_core
COPY services/backoffice services/backoffice
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package holidayops-backoffice --no-editable
# Static files collected at build time (throwaway key, see settings.DJANGO_BUILD).
ENV DJANGO_SETTINGS_MODULE=holidayops_bo.settings
RUN DJANGO_BUILD=1 STATIC_ROOT_OVERRIDE=/static /opt/venv/bin/django-admin collectstatic --noinput

FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=holidayops_bo.settings STATIC_ROOT_OVERRIDE=/static
RUN useradd --system --uid 10001 --home /app app
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --from=build /static /static
COPY services/backoffice/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
USER app
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/usr/local/bin/docker-entrypoint.sh"]
