import re

import pytest

from apps.accounts.tests.factories import UserFactory
from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db

ME = "/api/v1/players/me/"
BOOTSTRAP = "/api/v1/players/bootstrap/"


def test_a_logged_in_user_gets_a_player(client):
    user = UserFactory(name="Alice Example", email="alice@example.com")
    client.force_login(user)
    body = client.get(ME).json()
    assert body["is_guest"] is False
    assert body["email"] == "alice@example.com"
    assert body["display_name"] == "Alice Example"
    assert Player.objects.get(user=user).guest_token is None
    assert client.get(ME).json()["id"] == body["id"]  # created once
    assert Player.objects.count() == 1


def test_a_user_without_a_name_gets_a_generated_one(client):
    client.force_login(UserFactory(name=""))
    name = client.get(ME).json()["display_name"]
    assert re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+ \d{3}", name)


def test_the_session_wins_over_a_guest_cookie(client):
    guest = PlayerFactory()
    attach_guest(client, guest)
    user = UserFactory()
    client.force_login(user)
    body = client.get(ME).json()
    assert body["is_guest"] is False
    assert body["id"] != str(guest.pk)


def test_bootstrap_while_logged_in_returns_the_users_player(client, settings):
    client.force_login(UserFactory())
    response = json_post(client, BOOTSTRAP)
    assert response.json()["is_guest"] is False
    assert settings.GUEST_COOKIE_NAME not in response.cookies
    assert Player.objects.filter(user__isnull=True).count() == 0


def test_an_existing_user_player_is_reused(client):
    from apps.players.tests.factories import UserPlayerFactory

    player = UserPlayerFactory(display_name="Existing Player", xp=300)
    client.force_login(player.user)
    body = client.get(ME).json()
    assert (body["id"], body["display_name"], body["level"]) == (
        str(player.pk),
        "Existing Player",
        3,
    )
    assert Player.objects.count() == 1
