import pytest
from django.db import IntegrityError, transaction

from apps.analytics.models import AnalyticsEvent, PuzzleStats
from apps.analytics.tests.factories import (
    AnalyticsEventFactory,
    DailyPuzzleStatsFactory,
    StagePuzzleStatsFactory,
    WordStatsFactory,
)
from apps.game.models import GameSession
from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory

pytestmark = pytest.mark.django_db


def test_event_defaults():
    event = AnalyticsEventFactory()
    assert event.player is None
    assert event.props == {}
    assert event.platform == Player.Platform.WEB
    assert event.created_at is not None


def test_event_survives_player_deletion():
    player = PlayerFactory()
    event = AnalyticsEventFactory(player=player, props={"stage": 4})
    player.delete()
    event.refresh_from_db()
    assert event.player is None
    assert event.props == {"stage": 4}
    assert AnalyticsEvent.objects.count() == 1


def test_word_stats_defaults_and_uniqueness():
    stats = WordStatsFactory()
    assert (stats.guess_count, stats.unique_players) == (0, 0)
    assert (stats.as_target_plays, stats.as_target_wins) == (0, 0)
    assert stats.first_guessed_at is None
    with pytest.raises(IntegrityError), transaction.atomic():
        WordStatsFactory(word=stats.word)


def test_puzzle_stats_defaults():
    stats = DailyPuzzleStatsFactory()
    assert (stats.plays, stats.wins, stats.give_ups) == (0, 0, 0)
    assert (stats.total_guesses, stats.total_hints, stats.total_duration_ms) == (0, 0, 0)


def test_one_stats_row_per_daily():
    first = DailyPuzzleStatsFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        DailyPuzzleStatsFactory(daily=first.daily)


def test_one_stats_row_per_stage():
    first = StagePuzzleStatsFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        StagePuzzleStatsFactory(stage=first.stage)


def test_many_stats_rows_for_different_puzzles():
    DailyPuzzleStatsFactory()
    DailyPuzzleStatsFactory()
    StagePuzzleStatsFactory()
    StagePuzzleStatsFactory()
    assert PuzzleStats.objects.count() == 4


def test_daily_stats_reject_a_stage():
    with pytest.raises(IntegrityError), transaction.atomic():
        PuzzleStats.objects.create(
            mode=GameSession.Mode.DAILY,
            daily=DailyChallengeFactory(),
            stage=StageLevelFactory(),
        )


def test_stats_require_a_puzzle():
    with pytest.raises(IntegrityError), transaction.atomic():
        PuzzleStats.objects.create(mode=GameSession.Mode.STAGE)


def test_stats_deleted_with_their_puzzle():
    stats = StagePuzzleStatsFactory()
    stats.stage.delete()
    assert not PuzzleStats.objects.filter(pk=stats.pk).exists()
