import json

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_health_ok(client):
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "db": True,
        "embedder": "fake-v1",
        "dictionary": None,
    }


def test_health_reports_db_down(client, monkeypatch):
    monkeypatch.setattr("apps.core.api_views.database_ok", lambda: False)
    response = client.get("/api/v1/health/")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["db"] is False


def test_config_payload(client):
    response = client.get("/api/v1/config/")
    assert response.status_code == 200
    assert response.json() == {
        "guest_stage_limit": 3,
        "ads_enabled": False,
        "oauth_providers": ["google", "microsoft"],
        "ref_word_count": 0,
        "daily_epoch": "2026-01-01",
        "star_rules": {
            "three": {"max_guesses": 25, "max_hints": 0},
            "two": {"max_guesses": 60, "max_hints": 2},
        },
    }


def test_csrf_sets_cookie(client):
    response = client.get("/api/v1/auth/csrf/")
    assert response.status_code == 204
    assert response.cookies["csrftoken"].value


def test_schema_json_lists_public_endpoints(client):
    response = client.get("/api/v1/schema/", {"format": "json"})
    assert response.status_code == 200
    paths = json.loads(response.content)["paths"]
    assert {"/api/v1/health/", "/api/v1/config/", "/api/v1/auth/csrf/"} <= set(paths)


def test_schema_validates_without_warnings(tmp_path):
    call_command(
        "spectacular", "--validate", "--fail-on-warn", "--file", str(tmp_path / "schema.yml")
    )


def test_docs_available_when_enabled(client):
    assert client.get("/api/v1/docs/").status_code == 200
