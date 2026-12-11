import os

os.environ.setdefault("SECRET_KEY", "test-insecure-key")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-google-secret")
os.environ.setdefault("MICROSOFT_CLIENT_ID", "test-microsoft-id")
os.environ.setdefault("MICROSOFT_CLIENT_SECRET", "test-microsoft-secret")
from .base import *  # noqa: E402,F401,F403

DEBUG = False
API_DOCS_ENABLED = True
# Phase 03 adds the real FakeEmbedder at this path.
EMBEDDER_CLASS = "apps.embeddings.providers.fake.FakeEmbedder"
EMBEDDING_MODEL_KEY = "fake-v1"
EMBEDDING_DIM = 384
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
# Generous rates so ordinary tests never hit a limit; throttle tests lower them explicitly.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        **REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],  # noqa: F405
        "anon": "100000/min",
        "guess": "100000/min",
        "hint": "100000/min",
        "bootstrap": "100000/hour",
        "auth_start": "100000/hour",
    },
}
