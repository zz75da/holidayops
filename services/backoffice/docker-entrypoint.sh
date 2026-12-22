#!/bin/sh
# Apply Django's own migrations (backoffice schema only), then serve.
set -eu
django-admin migrate --noinput
exec gunicorn holidayops_bo.wsgi:application --bind 0.0.0.0:8000 --workers 2 --threads 2 \
    --access-logfile - --forwarded-allow-ips="*"
