import os

os.environ.setdefault("SECRET_KEY", "test-insecure-key")

from .base import *  # noqa: E402,F401,F403

DEBUG = False
API_DOCS_ENABLED = True
# Phase 03 adds the real FakeEmbedder at this path.
EMBEDDER_CLASS = "apps.embeddings.providers.fake.FakeEmbedder"
EMBEDDING_MODEL_KEY = "fake-v1"
EMBEDDING_DIM = 384
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
