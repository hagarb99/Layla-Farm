"""
Base Django settings for Layla Farm project.
"""
import os
from pathlib import Path

from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-only-layla-farm-insecure-secret-key-change-in-prod",
)

DEBUG = False

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    # Local apps
    "apps.accounts",
    "apps.customers",
    "apps.core",
    "apps.catalog",
    "apps.orders",
    "apps.dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.ActiveUserRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


def build_postgresql_config():
    """Return PostgreSQL database configuration dictionary from environment variables."""
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "layla_farm"),
        "USER": os.environ.get("DB_USER", "postgres"),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }


# Default to PostgreSQL; local settings may override with SQLite fallback via DB_ENGINE=sqlite
DATABASES = {
    "default": build_postgresql_config(),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization & Localization (English LTR + Arabic RTL)
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", _("English")),
    ("ar", _("العربية")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]

TIME_ZONE = "Africa/Cairo"
USE_I18N = True
USE_TZ = True

# Static & Media files
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Brand / Storefront Defaults
LAYLA_WHATSAPP_NUMBER = os.environ.get("LAYLA_WHATSAPP_NUMBER", "201061015541")
LAYLA_WHATSAPP_DISPLAY = "+20 106 101 5541"
LOW_STOCK_THRESHOLD = int(os.environ.get("LOW_STOCK_THRESHOLD", "5"))
LOGIN_URL = "dashboard:login"
CUSTOMER_LOGIN_URL = "customers:login"
LOGIN_REDIRECT_URL = "dashboard:overview"
LOGOUT_REDIRECT_URL = "core:home"

# Login rate limiting (IP + normalized email/username) and reverse-proxy IP handling
AUTH_RATE_LIMIT_MAX_ATTEMPTS = int(os.environ.get("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "5"))
AUTH_REGISTER_RATE_LIMIT_MAX_ATTEMPTS = int(
    os.environ.get("AUTH_REGISTER_RATE_LIMIT_MAX_ATTEMPTS", "10")
)
AUTH_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS = int(
    os.environ.get("AUTH_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS", "5")
)
AUTH_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("AUTH_RATE_LIMIT_WINDOW_SECONDS", "900"))
AUTH_TRUST_X_FORWARDED_FOR = os.environ.get("AUTH_TRUST_X_FORWARDED_FOR", "False").lower() in (
    "true",
    "1",
    "yes",
)
AUTH_TRUSTED_PROXY_IPS = [
    ip.strip()
    for ip in os.environ.get("AUTH_TRUSTED_PROXY_IPS", "").split(",")
    if ip.strip()
]

DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Layla Farm <no-reply@laylafarm.example>")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
