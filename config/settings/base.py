import datetime
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.players",
    "apps.words",
    "apps.embeddings",
    "apps.ranking",
    "apps.puzzles",
    "apps.game",
    "apps.gamification",
    "apps.analytics",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "apps.core.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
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
        "DIRS": [],
        "APP_DIRS": True,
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

DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://vajeh:vajeh@localhost:5432/vajeh")
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Vajeh application settings ---
SITE_URL = env("SITE_URL", default="http://localhost:3000")
ADMIN_URL = env("ADMIN_URL", default="admin/").strip("/") + "/"
GUEST_STAGE_LIMIT = env.int("GUEST_STAGE_LIMIT", default=3)
DAILY_EPOCH_DATE = datetime.date.fromisoformat(env("DAILY_EPOCH_DATE", default="2026-01-01"))
EMBEDDER_CLASS = env(
    "EMBEDDER_CLASS",
    default="apps.embeddings.providers.local_sbert.LocalSbertEmbedder",
)
EMBEDDING_MODEL_KEY = env("EMBEDDING_MODEL_KEY", default="minilm-l6-v2")
EMBEDDING_DIM = env.int("EMBEDDING_DIM", default=384)
ADS_ENABLED = env.bool("ADS_ENABLED", default=False)
IP_HASH_SALT = env("IP_HASH_SALT", default="dev-insecure-salt")

# --- Django REST framework ---
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.handlers.api_exception_handler",
    "NUM_PROXIES": env.int("NUM_PROXIES", default=0),
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/min",
        "guess": "90/min",
        "hint": "30/min",
        "bootstrap": "20/hour",
        "auth_start": "20/hour",
    },
}

# --- Logging (JSON to stdout, with request id) ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "apps.core.jsonlog.RequestIdFilter"}},
    "formatters": {"json": {"()": "apps.core.jsonlog.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "json",
        }
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

# --- API docs (OpenAPI) ---
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=False)  # Swagger UI only; off in prod

SPECTACULAR_SETTINGS = {
    "TITLE": "Vajeh API",
    "DESCRIPTION": "REST API for the Vajeh semantic word game.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "GameModeEnum": ["daily", "stage"],
        "SessionStatusEnum": ["in_progress", "won", "gave_up", "abandoned"],
    },
}

# --- Embeddings ---
EMBEDDING_MODEL_ID = env("EMBEDDING_MODEL_ID", default="sentence-transformers/all-MiniLM-L6-v2")
EMBEDDING_BATCH_SIZE = env.int("EMBEDDING_BATCH_SIZE", default=64)
HF_TOKEN = env("HF_TOKEN", default="")
# Verify against Hugging Face's current Inference docs before enabling this provider.
HF_INFERENCE_URL = env(
    "HF_INFERENCE_URL",
    default=(
        "https://router.huggingface.co/hf-inference/models/"
        "sentence-transformers/all-MiniLM-L6-v2/pipeline/feature-extraction"
    ),
)
HF_TIMEOUT_S = env.float("HF_TIMEOUT_S", default=10.0)

# --- Admin ---
# Max puzzles per bulk-add submission / bulk action (activation costs about 1 s each).
ADMIN_BULK_LIMIT = env.int("ADMIN_BULK_LIMIT", default=30)

# --- Guest identity ---
GUEST_COOKIE_NAME = "vajeh_guest"
GUEST_COOKIE_MAX_AGE = 400 * 24 * 60 * 60  # 400 days: the most browsers allow
GUEST_COOKIE_SECURE = env.bool("GUEST_COOKIE_SECURE", default=False)

# --- OAuth login (django-allauth) ---
# A provider is registered only when ALL of its credentials are in the environment. With none
# configured the app starts normally and offers no sign-in buttons.
OAUTH_URL_PREFIX = "accounts/"
# Providers whose "email verified" flag is trusted to link a new sign-in method to an existing
# account with the same email. Microsoft is left out on purpose: its email claim is not
# guaranteed to be verified.
OAUTH_TRUSTED_EMAIL_PROVIDERS = ("google", "apple")


def _credential(name: str) -> str:
    return env(name, default="").strip()


OAUTH_PROVIDER_SETTINGS: dict = {}

if _credential("GOOGLE_CLIENT_ID") and _credential("GOOGLE_CLIENT_SECRET"):
    OAUTH_PROVIDER_SETTINGS["google"] = {
        "APP": {
            "client_id": _credential("GOOGLE_CLIENT_ID"),
            "secret": _credential("GOOGLE_CLIENT_SECRET"),
            "key": "",
        }
    }

if _credential("MICROSOFT_CLIENT_ID") and _credential("MICROSOFT_CLIENT_SECRET"):
    OAUTH_PROVIDER_SETTINGS["microsoft"] = {
        "APP": {
            "client_id": _credential("MICROSOFT_CLIENT_ID"),
            "secret": _credential("MICROSOFT_CLIENT_SECRET"),
            "key": "",
        }
    }

_apple = {
    name: _credential(name)
    for name in ("APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY")
}
if all(_apple.values()):
    # allauth's Apple mapping: client_id = Services ID, secret = Key ID, key = Team ID.
    # Verify against allauth's Apple docs once an Apple developer account exists (Q-002).
    OAUTH_PROVIDER_SETTINGS["apple"] = {
        "APP": {
            "client_id": _apple["APPLE_CLIENT_ID"],
            "secret": _apple["APPLE_KEY_ID"],
            "key": _apple["APPLE_TEAM_ID"],
            "settings": {"certificate_key": _apple["APPLE_PRIVATE_KEY"].replace("\\n", "\n")},
        }
    }

OAUTH_PROVIDERS = tuple(OAUTH_PROVIDER_SETTINGS)  # registration order: google, microsoft, apple
SOCIALACCOUNT_PROVIDERS = OAUTH_PROVIDER_SETTINGS

INSTALLED_APPS += [
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    *(f"allauth.socialaccount.providers.{provider}" for provider in OAUTH_PROVIDERS),
]
SITE_ID = 1
MIDDLEWARE += ["allauth.account.middleware.AccountMiddleware"]
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

ACCOUNT_ADAPTER = "apps.accounts.adapters.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.SocialAccountAdapter"
ACCOUNT_USER_MODEL_USERNAME_FIELD = None  # the User model has no username
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
ACCOUNT_EMAIL_VERIFICATION = "none"  # the provider vouches for the email
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True  # /accounts/<p>/login/ redirects straight to the provider
SOCIALACCOUNT_STORE_TOKENS = False

# allauth reads the client IP for its rate limits; behind nginx it must be told how many
# proxies to trust (same value as the DRF throttles).
ALLAUTH_TRUSTED_PROXY_COUNT = env.int("NUM_PROXIES", default=0)
