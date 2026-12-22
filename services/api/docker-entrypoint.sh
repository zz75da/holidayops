#!/bin/sh
# Apply Alembic migrations (the API owns the ops schema), then serve.
set -eu
alembic -c /app/services/api/alembic.ini upgrade head
exec uvicorn --factory holidayops_api.main:app_factory --host 0.0.0.0 --port 8000 --proxy-headers
