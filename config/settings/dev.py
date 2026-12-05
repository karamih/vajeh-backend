import os

os.environ.setdefault("SECRET_KEY", "dev-insecure-key-change-me")

from .base import *  # noqa: E402,F401,F403

DEBUG = True
API_DOCS_ENABLED = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0", "backend"]
