"""Test settings: the throwaway database created by tests/support/testdb.py."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-django-key")

from holidayops_bo.settings import *  # noqa: F403
from holidayops_bo.settings import database_from_url

_HOST = os.environ.get("HOLIDAYOPS_TEST_DB_HOST", "127.0.0.1")
_PORT = os.environ.get("HOLIDAYOPS_TEST_DB_PORT", "55432")
DATABASES = {
    "default": {
        **database_from_url(
            f"postgresql://backoffice_app:test-only-pw@{_HOST}:{_PORT}/holidayops_test"
        ),
        "CONN_MAX_AGE": 0,
        # The database is created and migrated by the shared pytest fixture.
        "TEST": {"NAME": "holidayops_test"},
    }
}
DEBUG = False
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only
API_BASE_URL = "http://testserver"
