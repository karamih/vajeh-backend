import pytest
from django.test import Client
from rest_framework.throttling import SimpleRateThrottle

from apps.game.models import Guess
from apps.game.tests.factories import StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    return build_world(3)


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


@pytest.fixture
def session(guest, world):
    return StageSessionFactory(player=guest, stage=world.stages[0])


def guess(client, session, word):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/guesses/", {"word": word})


def hint(client, session):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/hint/")


def text(world, k):
    return world.ref.words[k].text


def set_rate(monkeypatch, scope, rate):
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, scope, rate)


def test_guesses_are_limited_per_player(client, guest, world, session, monkeypatch):
    set_rate(monkeypatch, "guess", "3/min")
    for k in (1, 2, 3):
        assert guess(client, session, text(world, k)).status_code == 200

    blocked = guess(client, session, text(world, 4))
    assert blocked.status_code == 429
    error = blocked.json()["error"]
    assert error["code"] == "rate_limited"
    assert error["details"]["retry_after"] > 0
    assert not Guess.objects.filter(word=world.ref.words[4]).exists()  # nothing was processed


def test_another_player_is_not_affected(client, guest, world, session, monkeypatch):
    set_rate(monkeypatch, "guess", "1/min")
    assert guess(client, session, text(world, 1)).status_code == 200
    assert guess(client, session, text(world, 2)).status_code == 429

    other = PlayerFactory()
    other_client = attach_guest(Client(), other)
    other_session = StageSessionFactory(player=other, stage=world.stages[0])
    assert guess(other_client, other_session, text(world, 1)).status_code == 200


def test_invalid_words_count_towards_the_limit(client, guest, world, session, monkeypatch):
    set_rate(monkeypatch, "guess", "2/min")
    assert guess(client, session, "zzzzqx").status_code == 422
    assert guess(client, session, "zzzzqy").status_code == 422
    assert guess(client, session, "zzzzqz").status_code == 429


def test_hints_have_their_own_limit(client, guest, world, session, monkeypatch):
    set_rate(monkeypatch, "guess", "1/min")
    set_rate(monkeypatch, "hint", "2/min")
    assert guess(client, session, text(world, 39)).status_code == 200  # rank 40: room for hints
    assert guess(client, session, text(world, 38)).status_code == 429  # guesses are used up
    assert hint(client, session).status_code == 200  # but hints are counted separately
    assert hint(client, session).status_code == 200
    blocked = hint(client, session)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_the_limits_apply_before_ownership_is_checked(client, guest, world, monkeypatch):
    set_rate(monkeypatch, "guess", "1/min")
    other = StageSessionFactory(stage=world.stages[0])  # not mine
    assert guess(client, other, "zzzzqx").status_code == 404
    assert guess(client, other, "zzzzqx").status_code == 429
