"""Django settings, from environment variables (see .env.example)."""

import os
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit

from holidayops_core.domain.config import current

_OPERATOR = current().operator  # brand names from domain.json

BASE_DIR = Path(__file__).resolve().parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, "1" if default else "0").lower() in {"1", "true", "yes"}


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = env_bool("DJANGO_DEBUG")
# DJANGO_BUILD=1 only during `collectstatic` in the image build: a throwaway key.
if os.environ.get("DJANGO_BUILD") == "1":
    SECRET_KEY = secrets.token_urlsafe(50)
else:
    SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_htmx",
    "holidayops_bo.accounts",
    "holidayops_bo.ops",
    "holidayops_bo.dashboard",
    "holidayops_bo.requests",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Before WhiteNoise so static files get the headers too.
    "holidayops_bo.security.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "holidayops_bo.urls"
WSGI_APPLICATION = "holidayops_bo.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "holidayops_bo.context_processors.brand",
            ],
        },
    },
]


def database_from_url(url: str) -> dict[str, object]:
    parts = urlsplit(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parts.path.lstrip("/"),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "localhost",
        "PORT": str(parts.port or 5432),
        # Django's own tables live in the `backoffice` schema; business tables are
        # read-only models with explicit "ops"."table" names (holidayops_bo.ops).
        "OPTIONS": {"options": "-c search_path=backoffice"},
        "CONN_MAX_AGE": 60,
    }


DATABASES = {
    "default": database_from_url(
        os.environ.get("DATABASE_URL", "postgresql://backoffice_app@localhost:5432/holidayops")
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Business models are owned by FastAPI/Alembic: no Django migrations for them.
MIGRATION_MODULES = {"ops": None}

AUTH_USER_MODEL = "accounts.User"
# Locks a (username, address) pair after 5 failed logins in 15 minutes (accounts.throttle).
AUTHENTICATION_BACKENDS = ["holidayops_bo.accounts.throttle.ThrottledModelBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Dar_es_Salaam"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]  # project-level assets (vendored htmx/Alpine, CSS)
STATIC_ROOT = Path(os.environ.get("STATIC_ROOT_OVERRIDE", BASE_DIR.parent.parent / "staticfiles"))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

# Security headers / cookies (local HTTP deployment; HTTPS settings documented in README).
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 3600
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# WhiteNoise sends `Access-Control-Allow-Origin: *` by default; same-origin pages need no CORS.
WHITENOISE_ALLOW_ALL_ORIGINS = False

# Business API and JWT (RS256, private key only on this side).
API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
API_TIMEOUT_SECONDS = float(os.environ.get("API_TIMEOUT_SECONDS", "10"))
JWT_PRIVATE_KEY_PATH = Path(os.environ.get("JWT_PRIVATE_KEY_PATH", "secrets/jwt_private.pem"))
JWT_ISSUER = os.environ.get("JWT_ISSUER", "holidayops-backoffice")
JWT_AUDIENCE = os.environ.get("JWT_AUDIENCE", "holidayops-api")
JWT_TTL_SECONDS = int(os.environ.get("JWT_TTL_SECONDS", "600"))

EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
DEFAULT_FROM_EMAIL = f"holidayops@{_OPERATOR.email_domain}"

UNFOLD = {
    "SITE_TITLE": f"{_OPERATOR.product} admin",
    "SITE_HEADER": f"{_OPERATOR.name} - {_OPERATOR.product}",
    "SHOW_HISTORY": True,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
