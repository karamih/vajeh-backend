import pytest
from django.test import Client

from apps.game.models import GameSession, Guess
from apps.game.tests.factories import StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db
Status = GameSession.Status
GUESS_KEYS = {"word", "rank", "proximity", "source", "index", "is_win", "is_new_best"}
SUMMARY_KEYS = {"guess_count", "hint_count", "best_rank", "status"}


@pytest.fixture
def world():
    return build_world(5)


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


@pytest.fixture
def session(guest, world):
    return StageSessionFactory(player=guest, stage=world.stages[0])


def hint(client, session):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/hint/")


def guess(client, session, word):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/guesses/", {"word": word})


def text(world, k):
    return world.ref.words[k].text


def error_of(response):
    return response.json()["error"]


def strings(value):
    """Every key and string value of a JSON payload, as a set of whole strings."""
    found = set()
    if isinstance(value, str):
        found.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            found.add(key)
            found |= strings(item)
    elif isinstance(value, list):
        for item in value:
            found |= strings(item)
    return found


def test_requires_an_identity(world):
    other = StageSessionFactory(stage=world.stages[0])
    response = hint(Client(), other)
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


def test_a_first_hint_with_no_guesses(client, world, session):
    response = hint(client, session)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"guess", "session"}
    assert set(body["guess"]) == GUESS_KEYS
    assert set(body["session"]) == SUMMARY_KEYS
    assert body["guess"]["source"] == "hint"
    assert body["guess"]["is_win"] is False
    assert body["guess"]["is_new_best"] is True
    assert body["guess"]["index"] == 1
    assert 2 <= body["guess"]["rank"] <= 40
    assert body["guess"]["word"] != text(world, 0)
    assert body["session"] == {
        "guess_count": 0,
        "hint_count": 1,
        "best_rank": body["guess"]["rank"],
        "status": "in_progress",
    }
    row = Guess.objects.get()
    assert (row.source, row.session, row.embedding_cache_hit) == ("hint", session, True)
    assert row.word.text == body["guess"]["word"]


def test_a_hint_aims_at_half_the_best_rank(client, world, session):
    guess(client, session, text(world, 20))  # rank 21
    body = hint(client, session).json()
    assert (body["guess"]["word"], body["guess"]["rank"]) == (text(world, 9), 10)
    assert body["guess"]["index"] == 2
    assert body["session"]["guess_count"] == 1
    assert body["session"]["hint_count"] == 1
    assert body["session"]["best_rank"] == 10  # the hint is now the best row


def test_repeated_hints_narrow_in_until_one_step_away(client, world, session):
    guess(client, session, text(world, 39))  # rank 40
    ranks = [hint(client, session).json()["guess"]["rank"] for _ in range(4)]
    assert ranks == [20, 10, 5, 2]
    response = hint(client, session)
    assert response.status_code == 409
    assert error_of(response)["code"] == "hint_unavailable"
    assert "one step away" in error_of(response)["message"]
    session.refresh_from_db()
    assert (session.hint_count, session.guess_count, session.best_rank) == (4, 1, 2)
    assert Guess.objects.filter(source="hint").count() == 4  # the refused one stored nothing


def test_hints_show_up_in_the_session_state(client, world, session):
    guess(client, session, text(world, 20))
    hint(client, session)
    state = client.get(f"/api/v1/game/sessions/{session.pk}/").json()
    assert [(g["word"], g["rank"], g["source"]) for g in state["guesses"]] == [
        (text(world, 9), 10, "hint"),
        (text(world, 20), 21, "guess"),
    ]
    assert (state["guess_count"], state["hint_count"], state["best_rank"]) == (1, 1, 10)


def test_typing_a_hinted_word_returns_the_hint_row(client, world, session):
    guess(client, session, text(world, 20))
    hinted = hint(client, session).json()["guess"]["word"]
    again = guess(client, session, hinted).json()
    assert again["already_guessed"] is True
    assert again["guess"]["source"] == "hint"
    assert again["session"]["guess_count"] == 1  # still not counted as a guess


def test_hints_lower_the_stars(client, world, session):
    guess(client, session, text(world, 39))
    for _ in range(3):
        hint(client, session)
    guess(client, session, text(world, 0))  # the win: 2 guesses, 3 hints
    session.refresh_from_db()
    assert (session.status, session.guess_count, session.hint_count) == (Status.WON, 2, 3)
    assert session.stars == 1


def test_one_hint_costs_a_star(client, world, session):
    hint(client, session)
    guess(client, session, text(world, 0))
    session.refresh_from_db()
    assert session.stars == 2


@pytest.mark.parametrize("status", [Status.WON, Status.GAVE_UP, Status.ABANDONED])
def test_a_finished_session_gives_no_hints(client, world, session, status):
    session.status = status
    session.save()
    response = hint(client, session)
    assert response.status_code == 409
    assert error_of(response)["code"] == "session_finished"
    assert not Guess.objects.exists()


def test_another_players_session_is_a_404(client, guest, world):
    other = StageSessionFactory(stage=world.stages[0])
    assert hint(client, other).status_code == 404
    assert not Guess.objects.exists()


def test_a_stale_index_is_a_503_and_nothing_is_stored(client, world, session):
    world.ref.version.is_active = False
    world.ref.version.save()
    response = hint(client, session)
    assert response.status_code == 503
    assert error_of(response)["code"] == "index_stale"
    session.refresh_from_db()
    assert session.hint_count == 0
    assert not Guess.objects.exists()


def test_the_hint_payload_never_contains_the_target_or_similarity(client, world, session):
    guess(client, session, text(world, 20))
    response = hint(client, session)
    body = response.json()
    assert "similarity" not in response.content.decode()
    assert "target_word" not in body
    assert text(world, 0) not in strings(body)
