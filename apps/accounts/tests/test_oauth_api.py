from urllib.parse import unquote

import pytest
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.oauth import DEFAULT_NEXT, SESSION_NEXT_KEY

pytestmark = pytest.mark.django_db

PROVIDERS = "/api/v1/auth/providers/"
START = "/api/v1/auth/oauth/{}/start/"


def error_of(response):
    return response.json()["error"]


def test_providers_lists_only_the_configured_ones(client):
    response = client.get(PROVIDERS)
    assert response.status_code == 200
    assert response.json() == [
        {"id": "google", "name": "Google", "start_url": "/api/v1/auth/oauth/google/start/"},
        {
            "id": "microsoft",
            "name": "Microsoft",
            "start_url": "/api/v1/auth/oauth/microsoft/start/",
        },
    ]
    assert "secret" not in response.content.decode()


def test_config_lists_the_same_providers(client):
    assert client.get("/api/v1/config/").json()["oauth_providers"] == ["google", "microsoft"]


def test_start_hands_over_to_allauth(client):
    response = client.get(START.format("google"), {"next": "/stages"})
    assert response.status_code == 302
    assert response["Location"] == "/accounts/google/login/?process=login"
    assert client.session[SESSION_NEXT_KEY] == "/stages"


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ("/stages/4", "/stages/4"),
        ("//evil.com", DEFAULT_NEXT),
        ("https://evil.com", DEFAULT_NEXT),
        ("javascript:alert(1)", DEFAULT_NEXT),
        (None, DEFAULT_NEXT),
    ],
)
def test_start_remembers_only_a_safe_next(client, sent, stored):
    client.get(START.format("google"), {} if sent is None else {"next": sent})
    assert client.session[SESSION_NEXT_KEY] == stored


@pytest.mark.parametrize("provider", ["github", "apple", "GOOGLE"])
def test_unknown_or_unconfigured_providers_are_a_404(client, provider):
    response = client.get(START.format(provider))
    assert response.status_code == 404
    assert error_of(response)["code"] == "not_found"


@pytest.mark.parametrize(
    ("provider", "host"),
    [
        ("google", "https://accounts.google.com/"),
        ("microsoft", "https://login.microsoftonline.com/"),
    ],
)
def test_the_whole_chain_ends_at_the_provider(client, provider, host):
    start = client.get(START.format(provider))
    response = client.get(start["Location"])
    assert response.status_code == 302
    assert response["Location"].startswith(host)
    assert f"client_id=test-{provider}-id" in response["Location"]
    assert f"/accounts/{provider}/login/callback/" in unquote(response["Location"])


def test_allauth_html_pages_are_not_mounted(client):
    for path in ("/accounts/login/", "/accounts/signup/", "/accounts/password/reset/"):
        assert client.get(path).status_code == 404


def test_start_is_rate_limited_per_ip(client, monkeypatch):
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "auth_start", "2/hour")
    for _ in range(2):
        assert client.get(START.format("google")).status_code == 302
    blocked = client.get(START.format("google"))
    assert blocked.status_code == 429
    assert error_of(blocked)["code"] == "rate_limited"
    assert error_of(blocked)["details"]["retry_after"] > 0
