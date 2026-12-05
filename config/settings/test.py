import os

os.environ.setdefault("SECRET_KEY", "test-insecure-key")

from .base import *  # noqa: E402,F401,F403

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
