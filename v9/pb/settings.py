import os
import re
import secrets
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get
MODE = env("PB_MODE", "demo")
if MODE not in ("demo", "test", "live"):
    raise ImproperlyConfigured("Unknown PB_MODE")
HOSTED = MODE != "demo" or env("PB_HOSTED") == "yes"
DEBUG = not HOSTED and env("PB_DEBUG") == "yes"
STRICT = HOSTED
if HOSTED:
    SECRET_KEY = os.environ["PB_SECRET"]
    if len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("PB_SECRET must have at least 50 characters")
    DATABASES = {"default": dj_database_url.parse(os.environ["DATABASE_URL"], conn_max_age=60)}
    if "postgresql" not in DATABASES["default"]["ENGINE"]:
        raise ImproperlyConfigured("PostgreSQL required")
    db = DATABASES["default"]
    options = db.setdefault("OPTIONS", {})
    if (
        not db["HOST"]
        or db["HOST"].startswith("/")
        or "host" in options
        or options.setdefault("sslmode", "verify-full") != "verify-full"
    ):
        raise ImproperlyConfigured("Hosted PostgreSQL requires certificate and hostname verification")
    ALLOWED_HOSTS = [os.environ["PB_HOST"]]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", ALLOWED_HOSTS[0]):
        raise ImproperlyConfigured("Set one exact host")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    if env("PB_TRUST_TLS_PROXY") == "yes":
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    folder = BASE_DIR / ".private"
    folder.mkdir(mode=0o700, exist_ok=True)
    key = folder / "app.key"
    if not key.exists():
        try:
            fd = os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(secrets.token_urlsafe(64))
        except FileExistsError:
            pass
    SECRET_KEY = key.read_text().strip()
    demo_db = env("PB_DEMO_DATABASE", "pb_dev")
    if not re.fullmatch("pb_dev|pb_qa_[a-z0-9]{6,32}", demo_db):
        raise ImproperlyConfigured("Use a dedicated local demo database")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": demo_db,
            "USER": "pb_local",
            "HOST": str(folder / "socket"),
        }
    }
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
PROFILE_PATH = Path(env("PB_PROFILES", str(BASE_DIR.parent / "docs/v9/build-kit/issuers.la-metro.json")))
INTAKE = env("PB_INTAKE", "yes" if MODE == "demo" else "no") == "yes"
DISPATCH = env("PB_DISPATCH", "yes" if MODE == "demo" else "no") == "yes"
AUTHORIZATIONS = env("PB_AUTHORIZE", "yes" if MODE == "demo" else "no") == "yes"
SECRET_DATA_KEY = os.environ["PB_DATA_KEY"] if HOSTED else SECRET_KEY
if len(SECRET_DATA_KEY) < 40:
    raise ImproperlyConfigured("Data key is too short")
if HOSTED and SECRET_DATA_KEY == SECRET_KEY:
    raise ImproperlyConfigured("Separate session and data keys are required")
ROOT_URLCONF = "pb.urls"
WSGI_APPLICATION = "pb.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "orders",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "pb.middleware.Privacy",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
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
                "pb.middleware.context",
            ]
        },
    }
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/Los_Angeles"
USE_TZ = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = HOSTED
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 6
SESSION_COOKIE_NAME = "pb_browser"
SECURE_REFERRER_POLICY = "same-origin"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
WHITENOISE_USE_FINDERS = not HOSTED
WHITENOISE_AUTOREFRESH = not HOSTED
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 6
DATA_UPLOAD_MAX_NUMBER_FIELDS = 70
EMAIL_BACKEND = (
    "django.core.mail.backends.locmem.EmailBackend"
    if MODE == "demo"
    else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = env("PB_SMTP_HOST", "")
EMAIL_PORT = 587
EMAIL_TIMEOUT = 10
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env("PB_SMTP_USER", "")
EMAIL_HOST_PASSWORD = env("PB_SMTP_PASSWORD", "")
DEFAULT_FROM_EMAIL = env("PB_FROM", "noreply@example.invalid")
SUPPORT = env("PB_SUPPORT", "")
CSRF_FAILURE_VIEW = "pb.middleware.bad_session"
LOGIN_URL = "/ops/login/"
LOGIN_REDIRECT_URL = "/ops/"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + v}
    for v in ["MinimumLengthValidator", "CommonPasswordValidator", "NumericPasswordValidator"]
]
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"quiet": {"class": "logging.NullHandler"}},
    "loggers": {
        k: {"handlers": ["quiet"], "propagate": False}
        for k in ("django.server", "django.request", "django.security", "httpx", "stripe")
    },
}
