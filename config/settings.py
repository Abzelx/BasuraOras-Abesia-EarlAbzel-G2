"""
Django settings for BasuraOras.

Secrets (SECRET_KEY, DATABASE_URL) come from environment variables, which are
loaded from a local ".env" file. ".env" is listed in .gitignore, so it is never
pushed to GitHub.
"""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Read variables from the .env file (if it exists) into os.environ.
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ---------------------------------------------------------------- Security
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")

DEBUG = env_bool("DEBUG", False)  # controlled from .env; defaults to False (safe) if the variable is missing
if not DEBUG and SECRET_KEY in ("change-me", "changeme"):
    raise ImproperlyConfigured("SECRET_KEY is still the placeholder. Generate a real one before turning DEBUG off.")
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
# Render sets RENDER_EXTERNAL_HOSTNAME (for example basuraoras.onrender.com) on every deploy.
RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# ---------------------------------------------------------------- Apps
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Our apps
    "locations",
    "accounts",
    "pickups",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves CSS/JS in production (must be right after SecurityMiddleware)
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],  # project-level templates (base.html, 403.html)
        "APP_DIRS": True,  # also look inside each app's templates/ folder
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------- Database
# PostgreSQL (local or Supabase) only. SQLite is not allowed for this project.
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise ImproperlyConfigured("DATABASE_URL is not set. Add your PostgreSQL/Supabase URL to .env.")
if DATABASE_URL.lower().startswith("sqlite"):
    raise ImproperlyConfigured("SQLite is not allowed. Use a PostgreSQL or Supabase DATABASE_URL.")

DATABASES = {"default": dj_database_url.parse(DATABASE_URL)}

# ---------------------------------------------------------------- Authentication
AUTH_USER_MODEL = "accounts.User"  # our custom user (with roles). Set BEFORE the first migration.

AUTHENTICATION_BACKENDS = ["accounts.backends.EmailOrUsernameBackend"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "accounts.validators.LetterAndNumberValidator"},
]

LOGIN_URL = "accounts:login"  # where @login_required sends logged-out users
LOGIN_REDIRECT_URL = "accounts:dashboard"  # where users go after logging in
LOGOUT_REDIRECT_URL = "accounts:login"

# ---------------------------------------------------------------- Security hardening
X_FRAME_OPTIONS = "DENY"  # nobody can embed the site in a frame (clickjacking)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True  # JavaScript cannot read the session cookie
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7  # sessions last 7 days (SDD BR-07)
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
if RENDER_EXTERNAL_HOSTNAME and f"https://{RENDER_EXTERNAL_HOSTNAME}" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")

if env_bool("USE_HTTPS", False):  # turn on in .env when the site is served over HTTPS
    # The host's load balancer handles HTTPS and forwards plain HTTP to Django with this header.
    # Without this line, SECURE_SSL_REDIRECT would redirect forever.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600

# Log server errors (500s) to the console instead of showing them to users.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False}},
}

# ---------------------------------------------------------------- Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------- Static files
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"  # `collectstatic` copies all static files here; WhiteNoise serves them

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},  # uploaded photos
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},  # gzip/brotli static files
}

# Uploaded files (profile photos). Stored on the server's disk; see README for the production note.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
