"""
Django settings for Aari Fashion World e-commerce platform.
Supports SQLite, Razorpay test/live mode via env vars, SMTP email,
and configurable SMS API providers.
"""
import os
from pathlib import Path
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-dev-fallback-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)

# ALLOWED_HOSTS = [
#     h.strip()
#     for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
#     if h.strip()
# ]

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]
RENDER_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if RENDER_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_HOSTNAME)

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
if RENDER_HOSTNAME:
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOSTNAME}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Project apps
    "accounts",
    "catalog",
    "orders",
    "bookings",
    "notifications",
    "dashboard",
]



MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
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
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "catalog.context_processors.storefront_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# DATABASES = {
#     "default": {
#         "ENGINE": "django.db.backends.sqlite3",
#         "NAME": BASE_DIR / "db.sqlite3",
#     }
# }



DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# added by reka for fix the issue of static files(css,js) not loading in production- for solve rendering/navigation issues 
WHITENOISE_USE_FINDERS = True

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "catalog:home"
LOGOUT_REDIRECT_URL = "catalog:home"

# Security defaults (hardened when DEBUG is False)
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # 5 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024  # 8 MB
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_IMAGE_BYTES = 5 * 1024 * 1024

if not DEBUG:
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# Currency & Market Settings
DEFAULT_CURRENCY = os.getenv("DEFAULT_CURRENCY", "INR").upper()
if DEFAULT_CURRENCY not in {"INR", "SGD"}:
    DEFAULT_CURRENCY = "INR"
SGD_EXCHANGE_RATE = float(os.getenv("SGD_EXCHANGE_RATE", "0.016"))  # 1 INR -> SGD

# Razorpay Configuration (Never expose secret in templates or JS)
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()

# Email Configuration
# added by reka for MRA Aari Fashion World email configuration
EMAIL_API_PROVIDER = os.getenv("EMAIL_API_PROVIDER", "").strip().lower()
EMAIL_API_KEY = os.getenv("EMAIL_API_KEY", "").strip()
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "8") or 8)

EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587") or 587)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "").strip()
DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL", "MRA Aari Fashion World <rekamca7@gmail.com>"
)
if EMAIL_HOST:
    EMAIL_BACKEND = os.getenv(
        "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"
    )
else:
    EMAIL_BACKEND = os.getenv(
        "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
    )

# SMS Configuration
SMS_PROVIDER = os.getenv("SMS_PROVIDER", "console").strip().lower()
SMS_SENDER_ID = os.getenv("SMS_SENDER_ID", "AARIFW").strip()
SMS_API_KEY = os.getenv("SMS_API_KEY", "").strip()
SMS_API_SECRET = os.getenv("SMS_API_SECRET", "").strip()
SMS_API_URL = os.getenv("SMS_API_URL", "").strip()
# SMS_TWILIO_ACCOUNT_SID = os.getenv("SMS_TWILIO_ACCOUNT_SID", "").strip()
# SMS_TWILIO_AUTH_TOKEN = os.getenv("SMS_TWILIO_AUTH_TOKEN", "").strip()
# SMS_TWILIO_FROM_NUMBER = os.getenv("SMS_TWILIO_FROM_NUMBER", "").strip()
# added by reka for MRA Aari Fashion World SMS configuration
SMS_TWILIO_ACCOUNT_SID = (
    os.getenv("SMS_TWILIO_ACCOUNT_SID") or os.getenv("TWILIO_ACCOUNT_SID") or ""
).strip()
SMS_TWILIO_AUTH_TOKEN = (
    os.getenv("SMS_TWILIO_AUTH_TOKEN") or os.getenv("TWILIO_AUTH_TOKEN") or ""
).strip()
SMS_TWILIO_FROM_NUMBER = (
    os.getenv("SMS_TWILIO_FROM_NUMBER") or os.getenv("TWILIO_FROM_NUMBER") or ""
).strip()

# Shop Owner & Staff Alert Recipients
# added by reka for MRA Aari Fashion World shop owner and staff alert recipients
STUDIO_EMAIL = (os.getenv("STUDIO_EMAIL") or os.getenv("OWNER_ALERT_EMAIL") or "").strip()
STUDIO_PHONE = (os.getenv("STUDIO_PHONE") or os.getenv("OWNER_ALERT_PHONE") or "").strip()
STAFF_ALERT_EMAILS = [
    e.strip() for e in os.getenv("STAFF_ALERT_EMAILS", "").split(",") if e.strip()
]
STAFF_ALERT_PHONES = [
    p.strip() for p in os.getenv("STAFF_ALERT_PHONES", "").split(",") if p.strip()
]

# Public base URL for email order images & tracking links
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
SITE_BASE_URL = (
    os.getenv("SITE_BASE_URL")
    or (f"https://{_render_host}" if _render_host else "")
).strip().rstrip("/")

# Logging
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        }
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
        "file": {
            "class": "logging.FileHandler",
            "filename": LOGS_DIR / "app.log",
            "formatter": "verbose",
            "encoding": "utf-8",
        },
    },
    "root": {"handlers": ["console", "file"], "level": "INFO"},
}
