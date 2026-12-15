"""Django settings. All secrets and environment-specific values come from environment variables."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Environment variable {name} is required.")
    return value


# Security audit L4: debug is off unless it is switched on on purpose (make run, tests and CI do this).
DEBUG = env("CSRD_DEBUG", "false").lower() == "true"

SECRET_KEY = env("CSRD_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("CSRD_SECRET_KEY is required when CSRD_DEBUG is false.")
    SECRET_KEY = "local-development-only-not-secret"

ALLOWED_HOSTS = [h for h in env("CSRD_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if h]
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "testserver", "[::1]"}
if DEBUG and not set(ALLOWED_HOSTS) <= _LOCAL_HOSTS:
    # Debug pages show settings, SQL and data. Never allow them on a host that is reachable from outside.
    raise ImproperlyConfigured("CSRD_DEBUG=true is only allowed with local hosts in CSRD_ALLOWED_HOSTS.")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "core",
    "tenancy",
    "administration",
    "accounts",
    "audit",
    "submissions",
    "attachments",
    "factors",
    "materiality",
    "datarequests",
    "calculations",
    "scope3",
    "review",
    "disclosures",
    "esrs",
    "facts",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.SessionLifetimeMiddleware",
    # Every page needs a logged-in user, except views marked @login_not_required (only the login page).
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "accounts.middleware.EnforceAccountSecurityMiddleware",
    "core.middleware.NumberFormatMiddleware",
    "core.middleware.ContextMiddleware",
    "core.request_cache.RequestCacheMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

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
                "core.context_processors.layout",
                "core.context_processors.tour",
            ],
            "builtins": ["core.templatetags.texts"],
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("CSRD_DB_NAME", "csrd"),
        "USER": env("CSRD_DB_USER", "csrd"),
        "PASSWORD": env("CSRD_DB_PASSWORD", "csrd-local-dev" if DEBUG else None, required=not DEBUG),
        "HOST": env("CSRD_DB_HOST", "localhost"),
        "PORT": env("CSRD_DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
OTP_TOTP_ISSUER = "CSRD Reporting Tool"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 8 * 60 * 60  # also the hard limit after login: accounts.services.MAX_SESSION_HOURS
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LANGUAGE_CODE = "en"
TIME_ZONE = "Europe/Amsterdam"
USE_I18N = False
USE_TZ = True

# Language files with all user-facing text (see CLAUDE.md section 2).
TEXTS_DIR = BASE_DIR / "locale"
TEXTS_LANGUAGE = "en"

STATIC_URL = "static/"

# Evidence files. Local folder in development; EU object storage in hosting (step after hosting decision).
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": env("CSRD_MEDIA_ROOT", str(REPO_DIR / "media"))},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

FIXTURE_FILE = REPO_DIR / "tests" / "fixtures" / "step02.json"
