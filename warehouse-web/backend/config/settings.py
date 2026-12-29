"""Shared Django settings for the local project scaffold."""

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
if DEBUG:
    CSRF_TRUSTED_ORIGINS.extend(["http://127.0.0.1:5173", "http://localhost:5173"])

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

# Independently approved Warehouse catalog target. Disabled unless fully configured.
WAREHOUSE_REGISTRAR = os.getenv("WAREHOUSE_REGISTRAR", "").strip()
WAREHOUSE_REGISTRATION_TARGET = tuple(os.getenv("WAREHOUSE_CATALOG_" + k, "").strip()
                                      for k in ("HOST", "PORT", "NAME", "USER"))

if os.getenv("WAREHOUSE_PRODUCTION") == "1":
    from django.core.exceptions import ImproperlyConfigured
    required = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_HOST", "POSTGRES_PORT", "QC_PRIVATE_ROOT")
    if (DEBUG or len(SECRET_KEY) < 50 or not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS
            or any(not os.getenv(key, "").strip() for key in required)
            or os.getenv("DATABASE_URL") or os.getenv("DJANGO_DB_ENGINE") != "postgresql"
            or not QC_PRIVATE_ROOT.is_absolute() or QC_PRIVATE_ROOT.resolve().is_relative_to(BASE_DIR)
            or any(not origin.startswith("https://") for origin in CSRF_TRUSTED_ORIGINS)):
        raise ImproperlyConfigured("Missing or unsafe Warehouse production configuration.")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_NAME = "warehouse_sessionid"
    CSRF_COOKIE_NAME = "warehouse_csrftoken"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
