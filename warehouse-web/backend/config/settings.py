"""Shared Django settings for the local project scaffold."""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "warehouse-datn-default-secret-change-in-prod")
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,.onrender.com").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "https://*.onrender.com").split(",")
    if origin.strip()
]
if DEBUG:
    CSRF_TRUSTED_ORIGINS.extend(["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"])
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "sales",
    "inventory",
    "access_audit",
    "integrations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"

_database_url = os.getenv("DATABASE_URL", "").strip()
if _database_url.startswith(("postgres://", "postgresql://")):
    _parsed = urlparse(_database_url)
    _q = parse_qs(_parsed.query)
    _pg_options = {k: v[0] for k, v in _q.items() if v}
    if "sslmode" not in _pg_options:
        _pg_options["sslmode"] = "require"
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _parsed.path.lstrip("/"),
            "USER": _parsed.username or "",
            "PASSWORD": _parsed.password or "",
            "HOST": _parsed.hostname or "127.0.0.1",
            "PORT": str(_parsed.port or 5432),
            "CONN_MAX_AGE": 120,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": _pg_options,
        }
    }
elif os.getenv("DJANGO_DB_ENGINE", "sqlite").strip().lower() == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR.parent / ".local_github_db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "datn_retail"),
            "USER": os.getenv("POSTGRES_USER", "datn_user"),
            "PASSWORD": os.environ["POSTGRES_PASSWORD"],
            "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
        }
    }

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "vi"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Local development stores messages as .eml files; it never opens an SMTP connection.
if DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = BASE_DIR.parent / ".local_emails"
else:
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
    EMAIL_HOST = os.getenv("EMAIL_HOST", "")
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
    EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "0") == "1"
    EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "15"))

PO_BUYER_NAME = os.getenv("PO_BUYER_NAME", "").strip()
PO_BUYER_ADDRESS = os.getenv("PO_BUYER_ADDRESS", "").strip()
PO_BUYER_PHONE = os.getenv("PO_BUYER_PHONE", "").strip()
PO_BUYER_EMAIL = os.getenv("PO_BUYER_EMAIL", "").strip()
PO_BUYER_TAX_CODE = os.getenv("PO_BUYER_TAX_CODE", "").strip()
PO_DESTINATION_ADDRESS = os.getenv("PO_DESTINATION_ADDRESS", "").strip()
DEFAULT_FROM_EMAIL = (os.getenv("DEFAULT_FROM_EMAIL") or PO_BUYER_EMAIL).strip()
PO_PDF_FONT_PATH = os.getenv(
    "PO_PDF_FONT_PATH",
    str(BASE_DIR / "inventory" / "assets" / "fonts" / "DejaVuSans.ttf"),
)
PO_PDF_FONT_BOLD_PATH = os.getenv(
    "PO_PDF_FONT_BOLD_PATH",
    str(BASE_DIR / "inventory" / "assets" / "fonts" / "DejaVuSans-Bold.ttf"),
)

# QC uploads are served only through an authenticated, point-scoped view.
QC_PRIVATE_ROOT = Path(os.getenv("QC_PRIVATE_ROOT", str(BASE_DIR.parent / ".private_qc")))
