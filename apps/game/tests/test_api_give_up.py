import pytest
from django.test import Client

from apps.game.models import GameSession, Guess
from apps.game.tests.factories import StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db
Status = GameSession.Status
START = "/api/v1/game/sessions/"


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


def give_up(client, session):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/give-up/")


def guess(client, session, word):
    return json_post(client, f"/api/v1/game/sessions/{session.pk}/guesses/", {"word": word})


def text(world, k):
    return world.ref.words[k].text


def error_of(response):
    return response.json()["error"]


def test_requires_an_identity(world):
    other = StageSessionFactory(stage=world.stages[0])
    response = give_up(Client(), other)
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


def test_giving_up_reveals_the_target_and_its_neighbors(client, world, session):
    guess(client, session, text(world, 20))
    response = give_up(client, session)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"target_word", "neighbors", "session"}
    assert body["target_word"] == text(world, 0)
    assert body["neighbors"] == [word.text for word in world.ref.words[1:11]]
    assert body["session"] == {
        "guess_count": 1,
        "hint_count": 0,
        "best_rank": 21,
        "status": "gave_up",
    }
    session.refresh_from_db()
    assert session.status == Status.GAVE_UP
    assert session.ended_at is not None
    assert session.duration_ms >= 0
    assert (session.stars, session.xp_awarded, session.is_first_win) == (None, 0, False)

    state = client.get(f"/api/v1/game/sessions/{session.pk}/").json()
    assert (state["status"], state["target_word"]) == ("gave_up", text(world, 0))


def test_giving_up_with_no_guesses(client, world, session):
    body = give_up(client, session).json()
    assert body["session"]["best_rank"] is None
    assert body["target_word"] == text(world, 0)


def test_giving_up_twice_is_refused(client, world, session):
    assert give_up(client, session).status_code == 200
    response = give_up(client, session)
    assert response.status_code == 409
    assert error_of(response)["code"] == "session_finished"


@pytest.mark.parametrize("status", [Status.WON, Status.ABANDONED])
def test_a_finished_session_cannot_be_given_up(client, session, status):
    session.status = status
    session.save()
    assert give_up(client, session).status_code == 409


def test_no_guesses_after_giving_up(client, world, session):
    give_up(client, session)
    response = guess(client, session, text(world, 5))
    assert response.status_code == 409
    assert error_of(response)["code"] == "session_finished"
    assert not Guess.objects.exists()


def test_another_players_session_is_a_404(client, guest, world):
    other = StageSessionFactory(stage=world.stages[0])
    assert give_up(client, other).status_code == 404
    other.refresh_from_db()
    assert other.status == Status.IN_PROGRESS


def test_giving_up_still_works_with_a_stale_index(client, world, session):
    world.ref.version.is_active = False
    world.ref.version.save()
    response = give_up(client, session)
    assert response.status_code == 200
    body = response.json()
    assert body["target_word"] == text(world, 0)
    assert body["neighbors"] == []  # no usable index: the answer is still revealed


# --- how finishing interacts with the stage rules ---------------------------------


def start_stage(client, number, **extra):
    return json_post(client, START, {"mode": "stage", "stage_number": number, **extra})


def test_giving_up_does_not_unlock_the_next_stage(client, world, session):
    give_up(client, session)
    response = start_stage(client, 2)
    assert response.status_code == 403
    assert error_of(response)["code"] == "stage_locked"


def test_winning_unlocks_the_next_stage(client, world, session):
    guess(client, session, text(world, 0))
    assert start_stage(client, 2).status_code == 200


def test_a_gave_up_stage_can_be_retried_and_won(client, world, session):
    give_up(client, session)
    retry = start_stage(client, 1, new_attempt=True).json()
    won = json_post(
        client, f"/api/v1/game/sessions/{retry['id']}/guesses/", {"word": text(world, 0)}
    )
    assert won.json()["session"]["status"] == "won"
    assert start_stage(client, 2).status_code == 200
