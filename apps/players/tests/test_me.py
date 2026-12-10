from datetime import timedelta

import pytest

from apps.core.utils import now, utc_today
from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_patch

pytestmark = pytest.mark.django_db

ME = "/api/v1/players/me/"


def test_requires_an_identity(client):
    response = client.get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "player_required"


def test_returns_the_cookie_players_data(client):
    player = PlayerFactory(display_name="Quick Fox 123", avatar_key="fox", xp=150)
    attach_guest(client, player)
    body = client.get(ME).json()
    assert body["id"] == str(player.pk)
    assert body["display_name"] == "Quick Fox 123"
    assert (body["xp"], body["level"], body["xp_into_level"], body["xp_for_next_level"]) == (
        150,
        2,
        50,
        200,
    )


def test_streak_is_shown_as_zero_when_stale(client):
    player = PlayerFactory(current_streak=5, best_streak=9, last_daily_win_date=utc_today())
    attach_guest(client, player)
    assert client.get(ME).json()["streak"] == 5
    player.last_daily_win_date = utc_today() - timedelta(days=2)
    player.save()
    body = client.get(ME).json()
    assert (body["streak"], body["best_streak"]) == (0, 9)


def test_patch_updates_name_and_avatar(client):
    player = PlayerFactory(display_name="Old Name", avatar_key="fox")
    attach_guest(client, player)
    response = json_patch(client, ME, {"display_name": "  Captain Vaj  ", "avatar_key": "owl"})
    assert response.status_code == 200
    assert response.json()["display_name"] == "Captain Vaj"
    player.refresh_from_db()
    assert (player.display_name, player.avatar_key) == ("Captain Vaj", "owl")


def test_patch_can_change_one_field(client):
    player = PlayerFactory(display_name="Old Name", avatar_key="fox")
    attach_guest(client, player)
    json_patch(client, ME, {"avatar_key": "wolf"})
    player.refresh_from_db()
    assert (player.display_name, player.avatar_key) == ("Old Name", "wolf")


def test_an_empty_patch_changes_nothing(client):
    player = PlayerFactory(display_name="Old Name")
    attach_guest(client, player)
    assert json_patch(client, ME, {}).status_code == 200
    player.refresh_from_db()
    assert player.display_name == "Old Name"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"display_name": ""}, "display_name"),
        ({"display_name": "   "}, "display_name"),
        ({"display_name": "x" * 41}, "display_name"),
        ({"display_name": "bad\nname"}, "display_name"),
        ({"display_name": "bad\x00name"}, "display_name"),
        ({"avatar_key": "dragon"}, "avatar_key"),
    ],
)
def test_invalid_profile_updates_are_rejected(client, payload, field):
    player = PlayerFactory(display_name="Old Name", avatar_key="fox")
    attach_guest(client, player)
    response = json_patch(client, ME, payload)
    assert response.status_code == 400
    assert field in response.json()["error"]["details"]
    player.refresh_from_db()
    assert (player.display_name, player.avatar_key) == ("Old Name", "fox")


def test_patch_requires_an_identity(client):
    assert json_patch(client, ME, {"display_name": "Nobody"}).status_code == 401


def test_last_seen_is_refreshed_only_after_five_minutes(client):
    player = PlayerFactory()
    attach_guest(client, player)

    stale = now() - timedelta(minutes=10)
    Player.objects.filter(pk=player.pk).update(last_seen_at=stale)
    client.get(ME)
    player.refresh_from_db()
    assert player.last_seen_at > stale + timedelta(minutes=9)

    recent = now() - timedelta(minutes=1)
    Player.objects.filter(pk=player.pk).update(last_seen_at=recent)
    client.get(ME)
    player.refresh_from_db()
    assert player.last_seen_at == recent
