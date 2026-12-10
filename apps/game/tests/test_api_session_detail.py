import uuid

import pytest

from apps.game.models import GameSession
from apps.game.tests.factories import GuessFactory, StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory, UserPlayerFactory
from apps.players.tests.helpers import attach_guest
from apps.ranking.models import TargetIndex
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db
Status = GameSession.Status
GUESS_KEYS = {"word", "rank", "proximity", "source", "index", "is_win"}


def url(session):
    return f"/api/v1/game/sessions/{session.pk}/"


@pytest.fixture
def world():
    return build_world(3)


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


def session_for(player, world, status=Status.IN_PROGRESS, **kwargs):
    return StageSessionFactory(player=player, stage=world.stages[0], status=status, **kwargs)


def test_requires_an_identity(client, world):
    session = session_for(PlayerFactory(), world)
    response = client.get(url(session))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "player_required"


def test_returns_the_state_of_an_own_session(client, guest, world):
    session = session_for(guest, world, guess_count=3, hint_count=1, best_rank=5)
    body = client.get(url(session)).json()
    assert body["id"] == str(session.pk)
    assert (body["mode"], body["stage_number"], body["status"]) == ("stage", 1, "in_progress")
    assert (body["guess_count"], body["hint_count"], body["best_rank"]) == (3, 1, 5)
    assert body["ref_count"] == 40
    assert "target_word" not in body


def test_guesses_are_sorted_by_rank_then_guess_order(client, guest, world):
    session = session_for(guest, world)
    GuessFactory(session=session, word=WordFactory(text="far"), rank=380, index_in_session=1)
    GuessFactory(
        session=session, word=WordFactory(text="hinted"), rank=5, index_in_session=3, source="hint"
    )
    GuessFactory(session=session, word=WordFactory(text="near"), rank=5, index_in_session=2)
    guesses = client.get(url(session)).json()["guesses"]
    assert [g["word"] for g in guesses] == ["near", "hinted", "far"]
    assert [g["source"] for g in guesses] == ["guess", "hint", "guess"]
    assert [g["index"] for g in guesses] == [2, 3, 1]
    assert all(set(g) == GUESS_KEYS for g in guesses)
    assert guesses[0]["is_win"] is False


def test_similarity_is_never_exposed(client, guest, world):
    session = session_for(guest, world)
    GuessFactory(session=session, similarity=0.123456, proximity=0.5)
    content = client.get(url(session)).content.decode()
    assert "similarity" not in content
    assert "0.123456" not in content


@pytest.mark.parametrize(
    ("status", "revealed"),
    [
        (Status.IN_PROGRESS, False),
        (Status.WON, True),
        (Status.GAVE_UP, True),
        (Status.ABANDONED, False),
    ],
)
def test_the_target_is_revealed_only_after_a_win_or_a_give_up(
    client, guest, world, status, revealed
):
    session = session_for(guest, world, status=status)
    body = client.get(url(session)).json()
    if revealed:
        assert body["target_word"] == world.stages[0].word.text
    else:
        assert "target_word" not in body


def test_an_in_progress_payload_never_contains_the_target(client, guest, world):
    session = session_for(guest, world)
    GuessFactory(session=session, word=world.ref.words[5], rank=6)
    body = client.get(url(session)).json()
    texts = set()

    def collect(value):
        if isinstance(value, str):
            texts.add(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                texts.add(key)
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(body)
    assert world.stages[0].word.text not in texts


def test_another_players_session_is_a_404(client, guest, world):
    other = session_for(PlayerFactory(), world)
    response = client.get(url(other))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_member_cannot_read_a_guests_session(client, world):
    guest_session = session_for(PlayerFactory(), world)
    member = UserPlayerFactory()
    client.force_login(member.user)
    assert client.get(url(guest_session)).status_code == 404


def test_an_unknown_session_is_a_404(client, guest):
    response = client.get(f"/api/v1/game/sessions/{uuid.uuid4()}/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_malformed_id_is_a_404(client, guest):
    response = client.get("/api/v1/game/sessions/not-a-uuid/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_ref_count_is_zero_without_an_index(client, guest, world):
    session = session_for(guest, world)
    TargetIndex.objects.all().delete()
    assert client.get(url(session)).json()["ref_count"] == 0


def test_reading_a_session_needs_no_index_and_makes_no_writes(
    client, guest, world, django_assert_max_num_queries
):
    session = session_for(guest, world)
    with django_assert_max_num_queries(8):
        assert client.get(url(session)).status_code == 200
    session.refresh_from_db()
    assert session.status == Status.IN_PROGRESS
