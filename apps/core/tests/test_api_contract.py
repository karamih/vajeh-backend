import json

import pytest

pytestmark = pytest.mark.django_db

METHODS = {"get", "post", "put", "patch", "delete"}

# Every endpoint of 04-API-SPEC that exists after Phase 06 step 1. Still to come in Phase 06:
# players/me/stats.
EXPECTED = {
    ("/api/v1/health/", "get"),
    ("/api/v1/config/", "get"),
    ("/api/v1/auth/csrf/", "get"),
    ("/api/v1/players/bootstrap/", "post"),
    ("/api/v1/players/me/", "get"),
    ("/api/v1/players/me/", "patch"),
    ("/api/v1/daily/today/", "get"),
    ("/api/v1/stages/progress/", "get"),
    ("/api/v1/stages/", "get"),
    ("/api/v1/game/sessions/", "post"),
    ("/api/v1/game/sessions/{session_id}/", "get"),
    ("/api/v1/game/sessions/{session_id}/guesses/", "post"),
    ("/api/v1/game/sessions/{session_id}/hint/", "post"),
    ("/api/v1/game/sessions/{session_id}/give-up/", "post"),
    ("/api/v1/game/sessions/{session_id}/result/", "get"),
    ("/api/v1/analytics/events/", "post"),
    ("/api/v1/auth/providers/", "get"),
    ("/api/v1/auth/oauth/{provider}/start/", "get"),
    ("/api/v1/auth/logout/", "post"),
}


def schema(client) -> dict:
    return json.loads(client.get("/api/v1/schema/", {"format": "json"}).content)


def test_the_schema_has_exactly_the_documented_endpoints(client):
    paths = schema(client)["paths"]
    actual = {
        (path, method) for path, item in paths.items() for method in item if method in METHODS
    }
    assert actual == EXPECTED


def test_operation_ids_are_unique_and_named(client):
    operations = [
        item[method]["operationId"]
        for item in schema(client)["paths"].values()
        for method in item
        if method in METHODS
    ]
    assert len(operations) == len(set(operations)) == len(EXPECTED)


def test_the_guess_response_documents_the_embedded_result(client):
    components = schema(client)["components"]["schemas"]
    assert "result" in components["GuessResponse"]["properties"]
    assert "result" not in components["GuessResponse"].get("required", [])
    assert "target_word" not in components["SessionState"].get("required", [])
