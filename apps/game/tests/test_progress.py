import pytest

from apps.game.models import GameSession
from apps.game.progress import (
    StageResult,
    daily_session_summary,
    stage_list_items,
    stage_progress,
    won_stage_results,
)
from apps.game.tests.factories import DailySessionFactory
from apps.game.tests.helpers import add_sessions
from apps.players.tests.factories import PlayerFactory, UserPlayerFactory
from apps.puzzles.tests.factories import StageLevelFactory
from apps.puzzles.tests.helpers import make_playable_daily, make_playable_stages

pytestmark = pytest.mark.django_db
WON = GameSession.Status.WON


# --- won_stage_results ------------------------------------------------------------


def test_results_keep_the_best_stars_and_fewest_guesses_over_attempts():
    stages = make_playable_stages(2)
    player = PlayerFactory()
    add_sessions(player, stages[:1], stars=1, guess_count=40)
    add_sessions(player, stages[:1], stars=3, guess_count=12, attempt_number=2)
    add_sessions(player, stages[:1], stars=2, guess_count=25, attempt_number=3)
    assert won_stage_results(player) == {1: StageResult(stars=3, best_guess_count=12)}


@pytest.mark.parametrize(
    "status",
    [GameSession.Status.IN_PROGRESS, GameSession.Status.GAVE_UP, GameSession.Status.ABANDONED],
)
def test_only_won_sessions_count(status):
    stages = make_playable_stages(1)
    player = PlayerFactory()
    add_sessions(player, stages, status=status)
    assert won_stage_results(player) == {}


def test_other_players_sessions_are_ignored():
    stages = make_playable_stages(2)
    other = PlayerFactory()
    add_sessions(other, stages)
    assert won_stage_results(PlayerFactory()) == {}


def test_results_can_be_limited_to_some_numbers():
    stages = make_playable_stages(4)
    player = PlayerFactory()
    add_sessions(player, stages)
    assert set(won_stage_results(player, [2, 3])) == {2, 3}


def test_stages_that_are_no_longer_playable_do_not_count():
    stages = make_playable_stages(2)
    player = PlayerFactory()
    add_sessions(player, stages)
    stages[0].is_approved = False
    stages[0].save()
    assert set(won_stage_results(player)) == {2}


# --- stage_progress ---------------------------------------------------------------


def test_progress_without_stages_is_all_zero():
    progress = stage_progress(PlayerFactory())
    assert (progress.total, progress.completed) == (0, 0)
    assert (progress.highest_unlocked, progress.total_stars) == (0, 0)


def test_a_new_player_starts_at_stage_one():
    make_playable_stages(5)
    progress = stage_progress(PlayerFactory())
    assert (progress.total, progress.completed, progress.highest_unlocked) == (5, 0, 1)


def test_progress_after_some_wins():
    stages = make_playable_stages(5)
    player = PlayerFactory()
    add_sessions(player, stages[:1], stars=3)
    add_sessions(player, stages[1:2], stars=1)
    progress = stage_progress(player)
    assert (progress.completed, progress.highest_unlocked, progress.total_stars) == (2, 3, 4)


def test_replays_count_a_stage_once_with_its_best_stars():
    stages = make_playable_stages(3)
    player = PlayerFactory()
    add_sessions(player, stages[:1], stars=1)
    add_sessions(player, stages[:1], stars=3, attempt_number=2)
    progress = stage_progress(player)
    assert (progress.completed, progress.total_stars) == (1, 3)


def test_when_everything_is_won_the_last_stage_is_the_highest():
    stages = make_playable_stages(3)
    player = PlayerFactory()
    add_sessions(player, stages)
    assert stage_progress(player).highest_unlocked == 3


def test_unplayable_stages_are_not_counted():
    make_playable_stages(2)
    StageLevelFactory(number=3, is_approved=True)  # never built
    assert stage_progress(PlayerFactory()).total == 2


def test_gaps_in_the_numbering_do_not_block_progress():
    first = make_playable_stages(2)  # 1, 2
    later = make_playable_stages(1, start=4, prefix="late")  # 4: number 3 is missing
    player = UserPlayerFactory()  # a member: the guest cap would lock stage 4 on its own
    add_sessions(player, first)
    assert stage_progress(player).highest_unlocked == 4
    states = {item["number"]: item["state"] for item in stage_list_items(player, [*first, *later])}
    assert states == {1: "completed", 2: "completed", 4: "unlocked"}


def test_a_guest_above_the_limit_stays_locked_even_across_a_gap():
    first = make_playable_stages(2)
    later = make_playable_stages(1, start=4, prefix="late")
    player = PlayerFactory()
    add_sessions(player, first)
    states = {
        item["number"]: (item["state"], item["locked_reason"])
        for item in stage_list_items(player, [*first, *later])
    }
    assert states[4] == ("locked", "login_required")


# --- stage_list_items -------------------------------------------------------------


def test_an_empty_window_gives_no_items():
    assert stage_list_items(PlayerFactory(), []) == []


def test_items_for_a_member_have_no_guest_cap(settings):
    settings.GUEST_STAGE_LIMIT = 3
    stages = make_playable_stages(6)
    player = UserPlayerFactory()
    add_sessions(player, stages[:4], stars=2, guess_count=20)
    items = stage_list_items(player, stages)
    assert [(item["number"], item["state"], item["locked_reason"]) for item in items] == [
        (1, "completed", None),
        (2, "completed", None),
        (3, "completed", None),
        (4, "completed", None),
        (5, "unlocked", None),
        (6, "locked", "previous_stage"),
    ]
    assert items[0]["stars"] == 2 and items[0]["best_guess_count"] == 20
    assert items[4]["stars"] is None and items[4]["best_guess_count"] is None


def test_items_for_a_guest_stop_at_the_limit(settings):
    settings.GUEST_STAGE_LIMIT = 3
    stages = make_playable_stages(6)
    player = PlayerFactory()
    add_sessions(player, stages[:2])
    states = [
        (i["number"], i["state"], i["locked_reason"]) for i in stage_list_items(player, stages)
    ]
    assert states == [
        (1, "completed", None),
        (2, "completed", None),
        (3, "unlocked", None),
        (4, "locked", "login_required"),
        (5, "locked", "login_required"),
        (6, "locked", "login_required"),
    ]


def test_the_window_looks_at_the_stage_before_it(settings):
    settings.GUEST_STAGE_LIMIT = 1000
    stages = make_playable_stages(6)
    player = PlayerFactory()
    add_sessions(player, stages[:3])  # 1-3 won
    window = stages[3:5]  # stages 4 and 5: stage 3 (outside the window) decides stage 4
    assert [i["state"] for i in stage_list_items(player, window)] == ["unlocked", "locked"]
    player_two = PlayerFactory()
    add_sessions(player_two, stages[:2])  # 1-2 won, 3 is not
    assert [i["state"] for i in stage_list_items(player_two, window)] == ["locked", "locked"]


# --- daily_session_summary --------------------------------------------------------


def test_daily_summary_is_none_before_playing():
    challenge = make_playable_daily("2026-12-05")
    assert daily_session_summary(PlayerFactory(), challenge) is None


def test_daily_summary_of_a_session():
    session = DailySessionFactory(
        status=WON, guess_count=7, best_rank=1, stars=2, daily=make_playable_daily("2026-12-05")
    )
    assert daily_session_summary(session.player, session.daily) == {
        "id": session.pk,
        "status": "won",
        "guess_count": 7,
        "best_rank": 1,
        "stars": 2,
    }


def test_daily_summary_ignores_other_players():
    session = DailySessionFactory(daily=make_playable_daily("2026-12-05"))
    assert daily_session_summary(PlayerFactory(), session.daily) is None
