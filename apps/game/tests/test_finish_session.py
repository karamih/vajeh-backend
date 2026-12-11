from datetime import date, timedelta

import pytest

from apps.analytics.models import PuzzleStats, WordStats
from apps.core.utils import now
from apps.game.models import GameSession
from apps.game.services import give_up, submit_guess, use_hint
from apps.game.tests.factories import DailySessionFactory, StageSessionFactory
from apps.game.tests.helpers import add_daily, build_world
from apps.players.tests.factories import PlayerFactory

pytestmark = pytest.mark.django_db
Status = GameSession.Status


@pytest.fixture
def world():
    return build_world(5)  # stage k's target is reference word k - 1


def word(world, k):
    return world.ref.words[k]


def play(player, world, stage_index, others, *, win=True):
    """A first-attempt stage session: guess `others` (reference word indexes), then the target."""
    stage = world.stages[stage_index]
    session = StageSessionFactory(player=player, stage=stage)
    for k in others:
        submit_guess(player, session.pk, word(world, k).text)
    if win:
        submit_guess(player, session.pk, stage.word.text)
    session.refresh_from_db()
    return session


def puzzle_stats(stage):
    return PuzzleStats.objects.get(stage=stage)


def word_stats(world, k):
    return WordStats.objects.get(word=word(world, k))


# --- a win ------------------------------------------------------------------------


def test_a_win_updates_puzzle_and_word_stats(world):
    player = PlayerFactory()
    session = play(player, world, 0, [5, 7])

    stats = puzzle_stats(world.stages[0])
    assert (stats.mode, stats.plays, stats.wins, stats.give_ups) == ("stage", 1, 1, 0)
    assert (stats.total_guesses, stats.total_hints) == (3, 0)
    assert stats.total_duration_ms == session.duration_ms

    for k in (5, 7):
        guessed = word_stats(world, k)
        assert (guessed.guess_count, guessed.unique_players) == (1, 1)
        assert guessed.as_target_plays == guessed.as_target_wins == 0
        assert guessed.first_guessed_at is not None
        assert guessed.first_guessed_at <= guessed.last_guessed_at

    target = word_stats(world, 0)
    assert (target.guess_count, target.unique_players) == (1, 1)  # the winning guess
    assert (target.as_target_plays, target.as_target_wins) == (1, 1)


def test_active_time_is_preferred_over_wall_clock_time(world):
    player = PlayerFactory()
    stage = world.stages[0]
    session = StageSessionFactory(player=player, stage=stage)
    GameSession.objects.filter(pk=session.pk).update(started_at=now() - timedelta(seconds=10))
    submit_guess(player, session.pk, word(world, 5).text, client_ms=1234)
    submit_guess(player, session.pk, stage.word.text, client_ms=1234)
    assert puzzle_stats(stage).total_duration_ms == 1234


def test_a_give_up_counts_as_a_play_without_a_win(world):
    player = PlayerFactory()
    stage = world.stages[0]
    session = StageSessionFactory(player=player, stage=stage)
    submit_guess(player, session.pk, word(world, 5).text)
    give_up(player, session.pk)

    stats = puzzle_stats(stage)
    assert (stats.plays, stats.wins, stats.give_ups, stats.total_guesses) == (1, 0, 1, 1)
    target = word_stats(world, 0)
    assert (target.as_target_plays, target.as_target_wins) == (1, 0)
    assert target.guess_count == 0  # the target was never typed
    assert word_stats(world, 5).guess_count == 1


def test_hints_count_in_puzzle_stats_but_not_as_guessed_words(world):
    player = PlayerFactory()
    stage = world.stages[0]
    session = StageSessionFactory(player=player, stage=stage)
    submit_guess(player, session.pk, word(world, 20).text)
    hinted = use_hint(player, session.pk).guess.word
    submit_guess(player, session.pk, stage.word.text)

    stats = puzzle_stats(stage)
    assert (stats.total_guesses, stats.total_hints) == (2, 1)
    assert not WordStats.objects.filter(word=hinted).exists()
    assert word_stats(world, 20).guess_count == 1


# --- several players and sessions -------------------------------------------------


def test_stats_accumulate_across_players(world):
    play(PlayerFactory(), world, 0, [5])
    play(PlayerFactory(), world, 0, [5, 6])
    stats = puzzle_stats(world.stages[0])
    assert (stats.plays, stats.wins, stats.total_guesses) == (2, 2, 5)
    shared = word_stats(world, 5)
    assert (shared.guess_count, shared.unique_players) == (2, 2)
    assert word_stats(world, 6).unique_players == 1
    assert word_stats(world, 0).as_target_plays == 2


def test_the_same_player_guessing_a_word_again_is_not_a_new_unique_player(world):
    player = PlayerFactory()
    play(player, world, 0, [5])
    play(player, world, 1, [5])  # another stage, same guessed word
    shared = word_stats(world, 5)
    assert (shared.guess_count, shared.unique_players) == (2, 1)


def test_only_first_attempts_count(world):
    player = PlayerFactory()
    first = play(player, world, 0, [5], win=False)
    give_up(player, first.pk)
    stage = world.stages[0]
    replay = StageSessionFactory(player=player, stage=stage, attempt_number=2)
    submit_guess(player, replay.pk, word(world, 6).text)
    submit_guess(player, replay.pk, stage.word.text)

    stats = puzzle_stats(stage)
    assert (stats.plays, stats.wins, stats.give_ups) == (1, 0, 1)  # the replay is ignored
    assert not WordStats.objects.filter(word=word(world, 6)).exists()
    assert word_stats(world, 0).as_target_plays == 1


def test_unfinished_sessions_leave_no_stats(world):
    player = PlayerFactory()
    play(player, world, 0, [5, 6], win=False)
    assert not PuzzleStats.objects.exists()
    assert not WordStats.objects.exists()


def test_a_daily_session_updates_the_daily_puzzle_stats(world):
    challenge = add_daily(world, date(2026, 12, 5), k=10)
    player = PlayerFactory()
    session = DailySessionFactory(player=player, daily=challenge)
    submit_guess(player, session.pk, word(world, 3).text)
    submit_guess(player, session.pk, challenge.word.text)

    stats = PuzzleStats.objects.get(daily=challenge)
    assert (stats.mode, stats.plays, stats.wins, stats.total_guesses) == ("daily", 1, 1, 2)
    assert stats.stage is None
    assert word_stats(world, 10).as_target_wins == 1


# --- robustness -------------------------------------------------------------------


def test_a_stats_failure_never_breaks_the_game(world, monkeypatch):
    def boom(session):
        raise RuntimeError("stats exploded")

    monkeypatch.setattr("apps.game.services.record_finished_session", boom)
    player = PlayerFactory()
    session = play(player, world, 0, [5])
    assert session.status == Status.WON
    assert session.stars == 3
    assert not PuzzleStats.objects.exists()


def test_finishing_sets_the_terminal_fields_once(world):
    player = PlayerFactory()
    session = play(player, world, 0, [5, 6, 7])
    assert session.status == Status.WON
    assert session.ended_at is not None
    assert (session.guess_count, session.hint_count, session.stars) == (4, 0, 3)
    assert session.best_rank == 1
