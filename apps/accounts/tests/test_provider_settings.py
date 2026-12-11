import json
import os
import subprocess
import sys

import pytest
from django.conf import settings

CREDENTIALS = (
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "MICROSOFT_CLIENT_ID",
    "MICROSOFT_CLIENT_SECRET",
    "APPLE_CLIENT_ID",
    "APPLE_TEAM_ID",
    "APPLE_KEY_ID",
    "APPLE_PRIVATE_KEY",
)
SCRIPT = """
import json
import django
django.setup()
from django.conf import settings
print(json.dumps({
    "providers": list(settings.OAUTH_PROVIDERS),
    "apps": [a for a in settings.INSTALLED_APPS if a.startswith("allauth.socialaccount.providers.")],
    "configured": settings.SOCIALACCOUNT_PROVIDERS,
}))
"""


def configured(**credentials) -> dict:
    """Start Django in a fresh process with exactly these credentials and report what it registered.
    (A blank value counts as set, so the test settings' defaults never leak in.)"""
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.test",
        **{name: "" for name in CREDENTIALS},
        **credentials,
    }
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize(
    "credentials",
    [
        {},
        {"GOOGLE_CLIENT_ID": "id"},
        {"GOOGLE_CLIENT_ID": "   ", "GOOGLE_CLIENT_SECRET": "secret"},
        {"APPLE_CLIENT_ID": "a", "APPLE_TEAM_ID": "b", "APPLE_KEY_ID": "c"},  # no private key
    ],
    ids=["nothing", "google_without_secret", "google_blank_id", "apple_without_key"],
)
def test_incomplete_credentials_register_nothing_and_never_crash(credentials):
    result = configured(**credentials)
    assert result["providers"] == []
    assert result["apps"] == []
    assert result["configured"] == {}


def test_google_registers_with_both_credentials():
    result = configured(GOOGLE_CLIENT_ID="gid", GOOGLE_CLIENT_SECRET="gsecret")
    assert result["providers"] == ["google"]
    assert result["apps"] == ["allauth.socialaccount.providers.google"]
    assert result["configured"] == {
        "google": {"APP": {"client_id": "gid", "secret": "gsecret", "key": ""}}
    }


def test_all_three_providers_register_in_a_fixed_order():
    result = configured(
        APPLE_CLIENT_ID="com.example.service",
        APPLE_TEAM_ID="TEAM123",
        APPLE_KEY_ID="KEY456",
        APPLE_PRIVATE_KEY="line1\\nline2",
        MICROSOFT_CLIENT_ID="mid",
        MICROSOFT_CLIENT_SECRET="msecret",
        GOOGLE_CLIENT_ID="gid",
        GOOGLE_CLIENT_SECRET="gsecret",
    )
    assert result["providers"] == ["google", "microsoft", "apple"]
    assert result["apps"] == [
        "allauth.socialaccount.providers.google",
        "allauth.socialaccount.providers.microsoft",
        "allauth.socialaccount.providers.apple",
    ]
    assert result["configured"]["apple"]["APP"] == {
        "client_id": "com.example.service",
        "secret": "KEY456",
        "key": "TEAM123",
        "settings": {"certificate_key": "line1\nline2"},
    }


def test_allauth_trusts_the_same_proxy_count_as_the_throttles():
    assert settings.ALLAUTH_TRUSTED_PROXY_COUNT == settings.REST_FRAMEWORK["NUM_PROXIES"]
