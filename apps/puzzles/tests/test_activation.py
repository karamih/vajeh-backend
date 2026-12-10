import pytest
from django.db import transaction

from apps.accounts.tests.factories import UserFactory
from apps.embeddings.models import EmbeddingCallLog
from apps.puzzles import services
from apps.puzzles.models import PipelineStatus, StageLevel
from apps.puzzles.services import activate_puzzle
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ref():
    return make_reference_set(30)


def approved_stage(**kwargs):
    return StageLevelFactory(is_approved=True, **kwargs)


# --- success ----------------------------------------------------------------------


def test_stage_activation_succeeds(ref):
    admin = UserFactory()
    stage = approved_stage(word=ref.words[0])

    result = activate_puzzle(stage, approved_by=admin)

    assert result.ok is True
    assert result.error == ""
    assert result.number == 1
    assert result.index_build_ms is not None
    assert result.total_ms >= 0
    stage.refresh_from_db()
    assert stage.number == 1
    assert stage.is_approved is True
    assert stage.pipeline_status == PipelineStatus.READY
    assert stage.pipeline_error == ""
    assert stage.approved_at is not None
    assert stage.approved_by == admin
    assert TargetIndex.objects.get().word == ref.words[0]


def test_daily_activation_succeeds_without_a_number(ref):
    daily = DailyChallengeFactory(word=ref.words[2], is_approved=True)
    result = activate_puzzle(daily)
    assert result.ok is True
    assert result.number is None
    daily.refresh_from_db()
    assert daily.pipeline_status == PipelineStatus.READY
    assert TargetIndex.objects.filter(word=ref.words[2]).exists()


def test_numbers_follow_activation_order(ref):
    numbers = []
    for k in range(3):
        stage = approved_stage(word=ref.words[k])
        activate_puzzle(stage)
        stage.refresh_from_db()
        numbers.append(stage.number)
    assert numbers == [1, 2, 3]


def test_next_number_is_the_highest_plus_one(ref):
    StageLevelFactory(number=5, is_approved=True)
    stage = approved_stage(word=ref.words[1])
    activate_puzzle(stage)
    assert stage.number == 6


def test_unnumbered_stages_do_not_count_towards_the_maximum(ref):
    StageLevelFactory(number=None)
    stage = approved_stage(word=ref.words[1])
    activate_puzzle(stage)
    assert stage.number == 1


def test_an_explicit_number_is_kept(ref):
    stage = approved_stage(word=ref.words[0], number=9)
    assert activate_puzzle(stage).number == 9
    stage.refresh_from_db()
    assert stage.number == 9
    later = approved_stage(word=ref.words[1])
    activate_puzzle(later)
    assert later.number == 10


# --- embedding --------------------------------------------------------------------


def test_a_word_without_a_vector_is_embedded_once_and_logged(ref, fake_embedder):
    stage = approved_stage(word=WordFactory(text="plainword"))
    result = activate_puzzle(stage)
    assert result.ok is True
    assert fake_embedder.calls == [["plainword"]]
    log = EmbeddingCallLog.objects.get()
    assert (log.context, log.success) == ("admin_save", True)
    assert TargetIndex.objects.get().ref_count == 31  # 30 reference words + the target


def test_a_word_with_a_vector_makes_no_provider_call(ref, fake_embedder):
    activate_puzzle(approved_stage(word=ref.words[0]))
    assert fake_embedder.calls == []
    assert EmbeddingCallLog.objects.count() == 0


def test_the_context_reaches_the_embedding_log(ref):
    activate_puzzle(approved_stage(word=WordFactory(text="plainword")), context="rebuild")
    assert EmbeddingCallLog.objects.get().context == "rebuild"


# --- failure ----------------------------------------------------------------------


def test_failure_reverts_approval_and_records_the_error():
    admin = UserFactory()
    stage = approved_stage(word=WordFactory(text="plainword"))  # and no dictionary at all

    result = activate_puzzle(stage, approved_by=admin)

    assert result.ok is False
    assert "no active dictionary" in result.error
    assert result.number is None
    stage.refresh_from_db()
    assert stage.is_approved is False
    assert stage.pipeline_status == PipelineStatus.FAILED
    assert "no active dictionary" in stage.pipeline_error
    assert stage.approved_at is None
    assert stage.approved_by is None
    assert stage.number is None
    assert not TargetIndex.objects.exists()


def test_failure_keeps_an_explicit_number():
    stage = approved_stage(number=4)
    assert activate_puzzle(stage).ok is False
    stage.refresh_from_db()
    assert stage.number == 4


def test_a_blocked_word_fails(ref):
    stage = approved_stage(word=WordFactory(text="rude", is_blocked=True))
    result = activate_puzzle(stage)
    assert result.ok is False
    assert "blocked" in result.error
    stage.refresh_from_db()
    assert stage.pipeline_status == PipelineStatus.FAILED
    assert not TargetIndex.objects.exists()


def test_an_embedding_failure_is_recorded_and_the_call_stays_logged(
    ref, fake_embedder, monkeypatch
):
    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)
    stage = approved_stage(word=WordFactory(text="plainword"))

    result = activate_puzzle(stage)

    assert result.ok is False
    assert "EmbeddingUnavailable" in result.error
    assert "model exploded" in result.error
    assert EmbeddingCallLog.objects.get().success is False
    stage.refresh_from_db()
    assert stage.pipeline_status == PipelineStatus.FAILED


def test_a_failure_after_the_index_is_built_rolls_the_savepoint_back(ref, monkeypatch):
    def boom(puzzle, approved_by):
        raise RuntimeError("boom")

    monkeypatch.setattr(services, "_mark_ready", boom)
    stage = approved_stage(word=ref.words[0])

    result = activate_puzzle(stage)

    assert result.ok is False
    assert "boom" in result.error
    assert stage.number is None  # restored in memory
    assert not TargetIndex.objects.exists()  # index build rolled back
    stage.refresh_from_db()
    assert stage.number is None
    assert stage.is_approved is False
    assert stage.pipeline_status == PipelineStatus.FAILED


def test_a_failure_does_not_break_the_callers_transaction():
    with transaction.atomic():
        stage = approved_stage()
        assert activate_puzzle(stage).ok is False
        assert StageLevel.objects.count() == 1  # the outer transaction is still usable


def test_a_failed_puzzle_can_be_approved_again_after_the_cause_is_fixed():
    stage = approved_stage(word=WordFactory(text="plainword"))
    assert activate_puzzle(stage).ok is False

    make_reference_set(30)  # the missing dictionary arrives
    stage.is_approved = True
    result = activate_puzzle(stage)

    assert result.ok is True
    stage.refresh_from_db()
    assert stage.pipeline_status == PipelineStatus.READY
    assert stage.pipeline_error == ""
    assert stage.number == 1


# --- preconditions and re-runs ----------------------------------------------------


def test_an_unapproved_puzzle_is_rejected(ref):
    with pytest.raises(ValueError, match="approved"):
        activate_puzzle(StageLevelFactory(word=ref.words[0]))


def test_an_unsaved_puzzle_is_rejected(ref):
    with pytest.raises(ValueError, match="saved"):
        activate_puzzle(StageLevel(word=ref.words[0], is_approved=True))


def test_a_rerun_rebuilds_the_index_and_keeps_the_number(ref):
    stage = approved_stage(word=ref.words[0])
    activate_puzzle(stage)
    first = TargetIndex.objects.get()

    result = activate_puzzle(stage)

    assert result.ok is True
    assert result.number == 1
    second = TargetIndex.objects.get()
    assert second.pk == first.pk
    assert second.built_at > first.built_at


def test_a_rerun_does_not_replace_the_original_approver(ref):
    first_admin, second_admin = UserFactory(), UserFactory()
    stage = approved_stage(word=ref.words[0])
    activate_puzzle(stage, approved_by=first_admin)
    activate_puzzle(stage, approved_by=second_admin)
    stage.refresh_from_db()
    assert stage.approved_by == first_admin
