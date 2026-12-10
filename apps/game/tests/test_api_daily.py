from datetime import date, timedelta

import pytest

from apps.game.models import GameSession
from apps.game.tests.factories import DailySessionFactory
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest
from apps.puzzles import services
from apps.puzzles.tests.helpers import make_playable_daily
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/daily/today/"
TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def _freeze_today(monkeypatch):
    monkeypatch.setattr(services, "utc_today", lambda: TODAY)


@pytest.fixture
def player(client):
    guest = PlayerFactory()
    attach_guest(client, guest)
    return guest


def test_requires_an_identity(client):
    response = client.get(URL)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "player_required"


def test_no_challenge_at_all_is_a_404(client, player):
    response = client.get(URL)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "daily_unavailable"


def test_todays_challenge(client, player):
    challenge = make_playable_daily(TODAY)
    body = client.get(URL).json()
    assert body == {
        "challenge_id": challenge.pk,
        "number": challenge.number,
        "date": "2026-12-05",
        "is_fallback": False,
        "session": None,
    }


def test_the_previous_challenge_is_repeated_when_today_has_none(client, player):
    make_playable_daily(TODAY - timedelta(days=3))
    yesterday = make_playable_daily(TODAY - timedelta(days=1))
    body = client.get(URL).json()
    assert body["is_fallback"] is True
    assert body["challenge_id"] == yesterday.pk
    assert body["date"] == "2026-12-04"
    assert body["number"] == yesterday.number


def test_a_challenge_that_was_not_built_is_ignored(client, player):
    from apps.puzzles.tests.factories import DailyChallengeFactory

    DailyChallengeFactory(date=TODAY, is_approved=True)  # pipeline still pending
    assert client.get(URL).status_code == 404


def test_the_session_of_the_player_is_summarized(client, player):
    challenge = make_playable_daily(TODAY)
    session = DailySessionFactory(
        player=player,
        daily=challenge,
        status=GameSession.Status.IN_PROGRESS,
        guess_count=7,
        best_rank=212,
    )
    assert client.get(URL).json()["session"] == {
        "id": str(session.pk),
        "status": "in_progress",
        "guess_count": 7,
        "best_rank": 212,
        "stars": None,
    }


def test_a_finished_session_shows_its_stars(client, player):
    challenge = make_playable_daily(TODAY)
    DailySessionFactory(
        player=player, daily=challenge, status=GameSession.Status.WON, best_rank=1, stars=3
    )
    session = client.get(URL).json()["session"]
    assert (session["status"], session["stars"], session["best_rank"]) == ("won", 3, 1)


def test_other_players_sessions_stay_private(client, player):
    challenge = make_playable_daily(TODAY)
    DailySessionFactory(daily=challenge)  # someone else's session
    assert client.get(URL).json()["session"] is None


def test_the_target_word_is_never_in_the_response(client, player):
    challenge = make_playable_daily(TODAY, word=WordFactory(text="lighthouse"))
    DailySessionFactory(player=player, daily=challenge)
    assert "lighthouse" not in client.get(URL).content.decode()


def test_cost_is_a_handful_of_queries(client, player, django_assert_max_num_queries):
    make_playable_daily(TODAY)
    with django_assert_max_num_queries(5):
        assert client.get(URL).status_code == 200
