import re

import pytest

from apps.players.guest_cookie import read_guest_token
from apps.players.models import Player
from apps.players.tests.helpers import json_post

pytestmark = pytest.mark.django_db

BOOTSTRAP = "/api/v1/players/bootstrap/"
PLAYER_KEYS = {
    "id",
    "is_guest",
    "display_name",
    "avatar_key",
    "xp",
    "level",
    "xp_into_level",
    "xp_for_next_level",
    "streak",
    "best_streak",
    "total_stars",
    "stages_completed",
    "plan",
    "email",
}


def test_creates_a_guest_with_a_signed_cookie(client, rf, settings):
    response = json_post(client, BOOTSTRAP)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == PLAYER_KEYS
    assert body["is_guest"] is True
    assert body["email"] is None
    assert body["plan"] == "free"
    assert (body["xp"], body["level"], body["xp_into_level"], body["xp_for_next_level"]) == (
        0,
        1,
        0,
        100,
    )
    assert (body["streak"], body["best_streak"]) == (0, 0)
    assert (body["total_stars"], body["stages_completed"]) == (0, 0)
    assert re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+ \d{3}", body["display_name"])

    player = Player.objects.get()
    assert str(player.pk) == body["id"]
    assert player.is_guest
    assert player.avatar_key == body["avatar_key"]

    cookie = response.cookies[settings.GUEST_COOKIE_NAME]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"
    request = rf.get("/")
    request.COOKIES[settings.GUEST_COOKIE_NAME] = cookie.value
    assert read_guest_token(request) == player.guest_token


def test_an_empty_body_is_fine(client):
    assert client.post(BOOTSTRAP, data="", content_type="application/json").status_code == 200


def test_a_form_body_is_unsupported(client):
    response = client.post(BOOTSTRAP, data={"platform": "web"})
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
    assert not Player.objects.exists()


def test_client_info_is_stored_on_creation(client):
    json_post(client, BOOTSTRAP, {"platform": "twa", "locale": "en-US", "tz_offset_min": 210})
    player = Player.objects.get()
    assert player.first_platform == "twa"
    assert player.locale == "en-US"
    assert player.tz_offset_min == 210


def test_is_idempotent_and_renews_the_cookie(client, settings):
    first = json_post(client, BOOTSTRAP)
    second = json_post(client, BOOTSTRAP)
    assert second.json()["id"] == first.json()["id"]
    assert Player.objects.count() == 1
    assert settings.GUEST_COOKIE_NAME in second.cookies  # sliding expiration


def test_an_existing_player_gets_fresh_client_info_but_keeps_the_first_platform(client):
    json_post(client, BOOTSTRAP, {"platform": "web"})
    json_post(client, BOOTSTRAP, {"platform": "pwa", "locale": "fa-IR", "tz_offset_min": -60})
    player = Player.objects.get()
    assert player.first_platform == "web"
    assert player.locale == "fa-IR"
    assert player.tz_offset_min == -60


def test_a_forged_cookie_gets_a_new_guest(client, settings):
    client.cookies[settings.GUEST_COOKIE_NAME] = "forged-value"
    response = json_post(client, BOOTSTRAP)
    assert response.status_code == 200
    assert Player.objects.count() == 1
    assert response.cookies[settings.GUEST_COOKIE_NAME].value != "forged-value"


def test_a_cookie_for_an_unknown_token_gets_a_new_guest(client, settings):
    import uuid

    from apps.players.guest_cookie import sign_guest_token

    client.cookies[settings.GUEST_COOKIE_NAME] = sign_guest_token(uuid.uuid4())
    json_post(client, BOOTSTRAP)
    assert Player.objects.count() == 1


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"platform": "desktop"}, "platform"),
        ({"tz_offset_min": 5000}, "tz_offset_min"),
        ({"tz_offset_min": "abc"}, "tz_offset_min"),
        ({"locale": "x" * 21}, "locale"),
    ],
)
def test_invalid_payloads_are_rejected(client, payload, field):
    response = json_post(client, BOOTSTRAP, payload)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert field in error["details"]
    assert not Player.objects.exists()
