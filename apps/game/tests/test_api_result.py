from datetime import date

import pytest
from django.test import Client

from apps.analytics.models import PuzzleStats
from apps.analytics.tests.factories import StagePuzzleStatsFactory
from apps.game.models import GameSession
from apps.game.tests.factories import DailySessionFactory, StageSessionFactory
from apps.game.tests.helpers import add_daily, add_sessions, build_world
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post
from apps.puzzles import services as puzzle_services

pytestmark = pytest.mark.django_db
Status = GameSession.Status
TODAY = date(2026, 12, 5)
RESULT_KEYS = {
    "status",
    "target_word",
    "mode",
    "stage_number",
    "stats",
    "closest",
    "neighbors",
    "stars",
    "xp_awarded",
    "level_up",
    "streak",
    "new_badges",
    "global",
    "next",
    "share_text",
}
STATS_KEYS = {
    "guess_count",
    "hint_count",
    "invalid_count",
    "duration_ms",
    "active_ms",
    "close_guesses",
    "far_guesses",
    "best_rank_timeline",
}


@pytest.fixture(autouse=True)
def _freeze_today(monkeypatch):
    monkeypatch.setattr(puzzle_services, "utc_today", lambda: TODAY)


@pytest.fixture
def world():
    return build_world(5)  # stage 1's target is ref word 0, so word k has rank k + 1


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


def post(client, path, data=None):
    return json_post(client, f"/api/v1{path}", data)


def text(world, k):
    return world.ref.words[k].text


def start_stage(client, number):
    return post(client, "/game/sessions/", {"mode": "stage", "stage_number": number}).json()["id"]


def guess(client, sid, word):
    return post(client, f"/game/sessions/{sid}/guesses/", {"word": word})


def result_of(client, sid):
    return client.get(f"/api/v1/game/sessions/{sid}/result/")


def error_of(response):
    return response.json()["error"]


# --- access -----------------------------------------------------------------------


def test_requires_an_identity(world):
    session = StageSessionFactory(stage=world.stages[0], status=Status.WON)
    response = result_of(Client(), session.pk)
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


def test_an_in_progress_session_has_no_result_yet(client, guest, world):
    sid = start_stage(client, 1)
    response = result_of(client, sid)
    assert response.status_code == 409
    assert error_of(response)["code"] == "session_not_finished"


def test_an_abandoned_session_has_no_result(client, guest, world):
    session = StageSessionFactory(player=guest, stage=world.stages[0], status=Status.ABANDONED)
    assert result_of(client, session.pk).status_code == 404


def test_another_players_result_is_a_404(client, guest, world):
    other = StageSessionFactory(stage=world.stages[0], status=Status.WON)
    response = result_of(client, other.pk)
    assert response.status_code == 404
    assert error_of(response)["code"] == "not_found"


# --- a won stage ------------------------------------------------------------------


def play_stage_one(client, world):
    """5 guesses, 1 hint, 1 invalid word, then the win. Word k has rank k + 1."""
    sid = start_stage(client, 1)
    for k in (30, 35, 12):
        guess(client, sid, text(world, k))
    hint = post(client, f"/game/sessions/{sid}/hint/").json()
    assert hint["guess"]["word"] == text(world, 5)  # half of the best rank 13 is rank 6
    assert guess(client, sid, "zzzzqx").status_code == 422
    guess(client, sid, text(world, 3))
    return sid, guess(client, sid, text(world, 0)).json()


def test_the_result_of_a_won_stage(client, guest, world):
    sid, win = play_stage_one(client, world)
    fetched = result_of(client, sid).json()

    assert win["result"] == fetched  # the winning response embeds the very same result
    assert set(fetched) == RESULT_KEYS
    assert set(fetched["stats"]) == STATS_KEYS
    assert (fetched["status"], fetched["mode"], fetched["stage_number"]) == ("won", "stage", 1)
    assert fetched["target_word"] == text(world, 0)

    stats = fetched["stats"]
    assert {key: stats[key] for key in STATS_KEYS - {"duration_ms"}} == {
        "guess_count": 5,
        "hint_count": 1,
        "invalid_count": 1,
        "active_ms": None,
        "close_guesses": 5,
        "far_guesses": 0,
        "best_rank_timeline": [31, 13, 6, 4, 1],
    }
    assert stats["duration_ms"] >= 0
    assert fetched["closest"] == [
        {"word": text(world, 3), "rank": 4},
        {"word": text(world, 12), "rank": 13},
        {"word": text(world, 30), "rank": 31},
        {"word": text(world, 35), "rank": 36},
    ]
    assert fetched["neighbors"] == [word.text for word in world.ref.words[1:11]]
    assert fetched["stars"] == 2  # one hint
    assert fetched["xp_awarded"] == 0  # Phase 06
    assert fetched["level_up"] is None
    assert fetched["streak"] == {"current": 0, "best": 0}
    assert fetched["new_badges"] == []
    assert fetched["global"] == {
        "avg_guesses": 5.0,
        "avg_duration_ms": stats["duration_ms"],
        "percentile_guesses": None,  # nobody else has won this stage
    }
    assert fetched["next"] == {"type": "stage", "stage_number": 2, "requires_login": False}
    assert fetched["share_text"] == "Vajeh stage 1 ⭐⭐ 5 guesses\n🟩🟩🟪🟪🟨"


def test_only_the_winning_response_embeds_the_result(client, guest, world):
    sid = start_stage(client, 1)
    assert "result" not in guess(client, sid, text(world, 5)).json()


def test_reading_the_result_is_idempotent_and_writes_nothing(client, guest, world):
    sid, _ = play_stage_one(client, world)
    first = result_of(client, sid).json()
    session = GameSession.objects.get(pk=sid)
    plays = PuzzleStats.objects.get(stage=world.stages[0]).plays

    assert result_of(client, sid).json() == first
    session_after = GameSession.objects.get(pk=sid)
    assert (session_after.updated_at, session_after.xp_awarded) == (
        session.updated_at,
        session.xp_awarded,
    )
    assert PuzzleStats.objects.get(stage=world.stages[0]).plays == plays == 1


def test_the_result_costs_a_bounded_number_of_queries(
    client, guest, world, django_assert_max_num_queries
):
    sid, _ = play_stage_one(client, world)
    with django_assert_max_num_queries(20):
        assert result_of(client, sid).status_code == 200


# --- a gave-up stage --------------------------------------------------------------


def test_the_result_of_a_given_up_stage(client, guest, world):
    sid = start_stage(client, 1)
    guess(client, sid, text(world, 20))
    post(client, f"/game/sessions/{sid}/give-up/")

    result = result_of(client, sid).json()
    assert set(result) == RESULT_KEYS
    assert (result["status"], result["target_word"]) == ("gave_up", text(world, 0))
    assert result["stars"] is None
    assert result["share_text"] is None
    assert result["next"] is None
    assert result["stats"]["best_rank_timeline"] == [21]
    assert result["closest"] == [{"word": text(world, 20), "rank": 21}]
    assert result["neighbors"] == [word.text for word in world.ref.words[1:11]]
    assert result["global"] == {
        "avg_guesses": 1.0,
        "avg_duration_ms": result["stats"]["duration_ms"],
        "percentile_guesses": None,
    }


# --- comparison with other players ------------------------------------------------


def test_percentile_and_averages(client, guest, world):
    stage = world.stages[0]
    StagePuzzleStatsFactory(
        stage=stage, plays=4, wins=4, total_guesses=100, total_duration_ms=240_000
    )
    for guess_count in (10, 20, 30, 40):
        add_sessions(PlayerFactory(), [stage], guess_count=guess_count)
    add_sessions(PlayerFactory(), [stage], guess_count=1, attempt_number=2)  # a replay: ignored
    add_sessions(PlayerFactory(), [stage], status=Status.GAVE_UP)  # not a win: ignored
    mine = StageSessionFactory(
        player=guest, stage=stage, status=Status.WON, guess_count=25, stars=2
    )
    add_sessions(guest, [stage], guess_count=2, attempt_number=2)  # my own replay: ignored

    result = result_of(client, mine.pk).json()
    assert result["global"] == {
        "avg_guesses": 25.0,
        "avg_duration_ms": 60_000,
        "percentile_guesses": 50,  # 2 of the 4 other winners needed more than 25 guesses
    }


def test_a_perfect_win_beats_everybody_and_a_tie_beats_nobody(client, guest, world):
    stage = world.stages[0]
    for guess_count in (5, 5, 8):
        add_sessions(PlayerFactory(), [stage], guess_count=guess_count)
    mine = StageSessionFactory(player=guest, stage=stage, status=Status.WON, guess_count=5)
    assert result_of(client, mine.pk).json()["global"]["percentile_guesses"] == 33  # only the 8


# --- what comes next --------------------------------------------------------------


def test_a_guest_finishing_the_last_free_stage_is_sent_to_the_gate(client, guest, world):
    session = StageSessionFactory(player=guest, stage=world.stages[2], status=Status.WON, stars=3)
    assert result_of(client, session.pk).json()["next"] == {
        "type": "stage",
        "stage_number": 4,
        "requires_login": True,
    }


def test_finishing_the_last_stage_points_back_to_the_daily(client, guest, world):
    session = StageSessionFactory(player=guest, stage=world.stages[4], status=Status.WON, stars=3)
    assert result_of(client, session.pk).json()["next"] == {
        "type": "daily",
        "stage_number": None,
        "requires_login": False,
    }


def test_a_daily_win_points_at_the_players_current_stage(client, guest, world):
    challenge = add_daily(world, TODAY)
    session = DailySessionFactory(
        player=guest, daily=challenge, status=Status.WON, guess_count=7, stars=3
    )
    result = result_of(client, session.pk).json()
    assert (result["mode"], result["stage_number"]) == ("daily", None)
    assert result["next"] == {"type": "stage", "stage_number": 1, "requires_login": False}
    assert result["share_text"] == f"Vajeh #{challenge.number} ⭐⭐⭐ 7 guesses"
    assert result["target_word"] == challenge.word.text
