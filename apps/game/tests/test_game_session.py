import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.game.models import GameSession
from apps.game.tests.factories import DailySessionFactory, StageSessionFactory
from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_defaults():
    session = DailySessionFactory()
    assert session.status == GameSession.Status.IN_PROGRESS
    assert session.attempt_number == 1
    assert (session.guess_count, session.invalid_count, session.hint_count) == (0, 0, 0)
    assert session.best_rank is None
    assert session.stars is None
    assert session.ended_at is None
    assert session.xp_awarded == 0
    assert session.is_first_win is False
    assert session.platform == Player.Platform.WEB
    assert session.started_at is not None


# --- mode / puzzle CHECK ----------------------------------------------------------


def test_daily_mode_rejects_a_stage():
    with pytest.raises(IntegrityError), transaction.atomic():
        DailySessionFactory(stage=StageLevelFactory())


def test_stage_mode_rejects_a_daily():
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(daily=DailyChallengeFactory())


def test_daily_mode_requires_a_daily():
    with pytest.raises(IntegrityError), transaction.atomic():
        DailySessionFactory(daily=None, word=WordFactory())


def test_stage_mode_requires_a_stage():
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(stage=None, word=WordFactory())


def test_mode_label_must_match_the_puzzle_type():
    daily = DailyChallengeFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        GameSession.objects.create(
            player=PlayerFactory(),
            mode=GameSession.Mode.STAGE,
            daily=daily,
            word=daily.word,
            was_guest=True,
        )


# --- uniqueness -------------------------------------------------------------------


def test_one_daily_session_per_player():
    first = DailySessionFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        DailySessionFactory(player=first.player, daily=first.daily)


def test_same_daily_for_different_players_is_allowed():
    first = DailySessionFactory()
    DailySessionFactory(daily=first.daily)


def test_stage_attempt_number_is_unique_per_player_and_stage():
    first = StageSessionFactory(status=GameSession.Status.WON)
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(player=first.player, stage=first.stage, status=GameSession.Status.WON)


def test_only_one_in_progress_session_per_player_and_stage():
    first = StageSessionFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(player=first.player, stage=first.stage, attempt_number=2)


def test_new_attempt_allowed_after_previous_one_finished():
    first = StageSessionFactory(status=GameSession.Status.WON)
    StageSessionFactory(player=first.player, stage=first.stage, attempt_number=2)


def test_several_finished_attempts_allowed():
    first = StageSessionFactory(status=GameSession.Status.GAVE_UP)
    StageSessionFactory(
        player=first.player,
        stage=first.stage,
        attempt_number=2,
        status=GameSession.Status.ABANDONED,
    )


def test_different_players_can_play_the_same_stage_at_once():
    first = StageSessionFactory()
    StageSessionFactory(stage=first.stage)


def test_one_player_can_have_in_progress_sessions_on_different_stages():
    first = StageSessionFactory()
    StageSessionFactory(player=first.player)


# --- value checks -----------------------------------------------------------------


def test_attempt_number_must_be_positive():
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(attempt_number=0)


@pytest.mark.parametrize("stars", [0, 4])
def test_stars_out_of_range_rejected(stars):
    with pytest.raises(IntegrityError), transaction.atomic():
        StageSessionFactory(stars=stars)


@pytest.mark.parametrize("stars", [None, 1, 2, 3])
def test_stars_in_range_accepted(stars):
    assert StageSessionFactory(stars=stars).stars == stars


def test_was_guest_must_be_set_explicitly():
    stage = StageLevelFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        GameSession.objects.create(
            player=PlayerFactory(),
            mode=GameSession.Mode.STAGE,
            stage=stage,
            word=stage.word,
        )


# --- relations --------------------------------------------------------------------


def test_deleting_player_deletes_their_sessions():
    session = StageSessionFactory()
    session.player.delete()
    assert not GameSession.objects.filter(pk=session.pk).exists()


def test_puzzle_with_sessions_cannot_be_deleted():
    session = StageSessionFactory()
    with pytest.raises(ProtectedError):
        session.stage.delete()
    daily_session = DailySessionFactory()
    with pytest.raises(ProtectedError):
        daily_session.daily.delete()
