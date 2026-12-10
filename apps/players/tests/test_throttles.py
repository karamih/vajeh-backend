import pytest
from django.test import Client
from rest_framework.throttling import SimpleRateThrottle

from apps.players.models import Player
from apps.players.tests.helpers import json_post

pytestmark = pytest.mark.django_db

BOOTSTRAP = "/api/v1/players/bootstrap/"


def test_documented_rates():
    from config.settings import base

    assert base.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] == {
        "anon": "120/min",
        "guess": "90/min",
        "hint": "30/min",
        "bootstrap": "20/hour",
        "auth_start": "20/hour",
    }


def test_only_new_guests_count_towards_the_bootstrap_limit(monkeypatch):
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "bootstrap", "2/hour")
    first, second, third = Client(), Client(), Client()

    assert json_post(first, BOOTSTRAP).status_code == 200
    assert json_post(second, BOOTSTRAP).status_code == 200
    blocked = json_post(third, BOOTSTRAP)
    assert blocked.status_code == 429
    error = blocked.json()["error"]
    assert error["code"] == "rate_limited"
    assert error["details"]["retry_after"] > 0
    assert Player.objects.count() == 2

    for _ in range(5):  # existing identities are never throttled
        assert json_post(first, BOOTSTRAP).status_code == 200
