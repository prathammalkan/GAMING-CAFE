import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

IS_HOSTED_ENV = bool(
    os.getenv("VERCEL") == "1"
    or os.getenv("RAILWAY_ENVIRONMENT")
    or os.getenv("RAILWAY_PUBLIC_DOMAIN")
)
RUNNING_TEST = "test" in sys.argv
RUNNING_BUILD_CMD = len(sys.argv) > 1 and sys.argv[1] in {
    "collectstatic",
    "makemigrations",
    "migrate",
}

DEBUG = os.getenv("DEBUG", "False" if IS_HOSTED_ENV else "True") == "True"

_env_secret_key = os.getenv("SECRET_KEY", "").strip()
if _env_secret_key:
    if not DEBUG and (
        _env_secret_key.startswith("django-insecure-") or len(_env_secret_key) < 50
    ):
        raise ImproperlyConfigured(
            "SECRET_KEY must be at least 50 characters and not prefixed with 'django-insecure-' when DEBUG=False."
        )
    SECRET_KEY = _env_secret_key
elif DEBUG or RUNNING_TEST or RUNNING_BUILD_CMD:
    SECRET_KEY = get_random_secret_key()
else:
    raise ImproperlyConfigured(
        "SECRET_KEY environment variable is required when DEBUG=False."
    )


def split_csv(value):
    return [item.strip() for item in value.split(",") if item.strip()]


def normalize_host(value):
    cleaned = value.strip()
    if cleaned.startswith("https://"):
        cleaned = cleaned[len("https://") :]
    elif cleaned.startswith("http://"):
        cleaned = cleaned[len("http://") :]
    return cleaned.split("/")[0]


ALLOWED_HOSTS = split_csv(
    os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,.vercel.app,.railway.app")
)
for env_host_var in (
    "RAILWAY_PUBLIC_DOMAIN",
    "VERCEL_URL",
    "VERCEL_BRANCH_URL",
    "VERCEL_PROJECT_PRODUCTION_URL",
):
    host_val = normalize_host(os.getenv(env_host_var, ""))
    if host_val and host_val not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(host_val)


# Application definition

INSTALLED_APPS = [
    "whitenoise.runserver_nostatic",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "gamezone.urls"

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
                "core.context_processors.cart_context",
            ],
        },
    },
]

WSGI_APPLICATION = "gamezone.wsgi.application"


# Database

database_url = os.getenv("DATABASE_URL", "").strip()

if database_url:
    DATABASES = {
        "default": dj_database_url.parse(
            database_url,
            conn_max_age=600,
            ssl_require=not DEBUG,
        )
    }
else:
    if os.getenv("VERCEL") == "1":
        db_path = Path("/tmp") / "db.sqlite3"
    else:
        db_path = BASE_DIR / "db.sqlite3"

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
        }
    }


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("TIME_ZONE", "Asia/Kolkata")
USE_I18N = True
USE_TZ = True


# Static and media files

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if RUNNING_TEST
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}
WHITENOISE_MANIFEST_STRICT = False

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"


# CSRF & Security hardening

CSRF_TRUSTED_ORIGINS = split_csv(
    os.getenv("CSRF_TRUSTED_ORIGINS", "https://*.vercel.app,https://*.railway.app")
)
for env_host_var in (
    "RAILWAY_PUBLIC_DOMAIN",
    "VERCEL_URL",
    "VERCEL_BRANCH_URL",
    "VERCEL_PROJECT_PRODUCTION_URL",
):
    host_val = normalize_host(os.getenv(env_host_var, ""))
    if host_val:
        origin = f"https://{host_val}"
        if origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(origin)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = (
    os.getenv("SECURE_SSL_REDIRECT", "True" if not DEBUG else "False") == "True"
    and not DEBUG
    and not RUNNING_TEST
)
SECURE_HSTS_SECONDS = 31536000 if (not DEBUG and not RUNNING_TEST) else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG and not RUNNING_TEST
SECURE_HSTS_PRELOAD = not DEBUG and not RUNNING_TEST
SESSION_COOKIE_SECURE = not DEBUG and not RUNNING_TEST
CSRF_COOKIE_SECURE = not DEBUG and not RUNNING_TEST
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
