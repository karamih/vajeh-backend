import os
import subprocess
import sys

from django.conf import settings

PROD_ENV = {
    "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    "SECRET_KEY": "prod-check-" + "abcdefghij" * 6,
    "ALLOWED_HOSTS": "vajeh.lol",
    "CSRF_TRUSTED_ORIGINS": "https://vajeh.lol",
    "SITE_URL": "https://vajeh.lol",
    "IP_HASH_SALT": "prod-check-salt",
}


def run_python(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args],
        cwd=settings.BASE_DIR,
        env={**os.environ, **PROD_ENV},
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_check_deploy_is_clean():
    result = run_python("manage.py", "check", "--deploy", "--fail-level", "WARNING")
    assert result.returncode == 0, result.stdout + result.stderr


def test_swagger_docs_not_routed_in_prod():
    script = (
        "import django; django.setup(); "
        "from django.urls import resolve; "
        "print(resolve('/api/v1/docs/').func.__name__)"
    )
    result = run_python("-c", script)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "api_not_found"
