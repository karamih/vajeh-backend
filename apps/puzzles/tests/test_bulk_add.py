import pytest

from apps.accounts.tests.factories import UserFactory
from apps.puzzles.bulk import (
    REASON_BLOCKED,
    REASON_DUPLICATE,
    REASON_EXISTS,
    REASON_INVALID,
    bulk_add_stages,
)
from apps.puzzles.models import PipelineStatus, StageLevel
from apps.puzzles.tests.factories import StageLevelFactory
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set
from apps.words.models import Word
from apps.words.tests.factories import WordFactory, alpha

pytestmark = pytest.mark.django_db


@pytest.fixture
def ref():
    return make_reference_set(30)


def test_one_hundred_words_get_contiguous_numbers(ref, fake_embedder):
    words = [f"bulk{alpha(i)}" for i in range(100)]

    report = bulk_add_stages(words, approve=True)

    assert report.skipped == report.failed == report.activation_failed == []
    assert [number for _, number in report.created] == list(range(1, 101))
    numbers = StageLevel.objects.order_by("number").values_list("number", flat=True)
    assert list(numbers) == list(range(1, 101))
    assert TargetIndex.objects.count() == 100
    assert len(fake_embedder.calls) == 100  # each new word embedded exactly once


def test_numbers_follow_input_order(ref):
    report = bulk_add_stages(["zebra", "apple", "mango"], approve=True)
    assert report.created == [("zebra", 1), ("apple", 2), ("mango", 3)]


def test_numbers_continue_after_existing_stages(ref):
    StageLevelFactory(number=5, is_approved=True)
    report = bulk_add_stages(["zebra", "apple"], approve=True)
    assert report.created == [("zebra", 6), ("apple", 7)]


def test_without_approval_stages_are_created_unnumbered(ref, fake_embedder):
    report = bulk_add_stages(["zebra", "apple"], approve=False)
    assert report.created == [("zebra", None), ("apple", None)]
    for stage in StageLevel.objects.all():
        assert stage.is_approved is False
        assert stage.number is None
        assert stage.pipeline_status == PipelineStatus.PENDING
    assert not TargetIndex.objects.exists()
    assert fake_embedder.calls == []


def test_every_line_is_classified(ref):
    StageLevelFactory(word=WordFactory(text="taken"))
    WordFactory(text="rude", is_blocked=True)
    lines = [
        "Ocean",
        "",
        "# comment",
        "ocean",
        "OCEAN ",
        "bad word",
        "ab1",
        "rude",
        "taken",
        "river",
    ]

    report = bulk_add_stages(lines, approve=True)

    assert report.created == [("ocean", 1), ("river", 2)]  # a failure never uses up a number
    assert report.skipped == [
        ("ocean", REASON_DUPLICATE),
        ("ocean", REASON_DUPLICATE),
        ("taken", REASON_EXISTS),
    ]
    assert report.failed == [
        ("bad word", REASON_INVALID),
        ("ab1", REASON_INVALID),
        ("rude", REASON_BLOCKED),
    ]
    assert report.activation_failed == []
    assert report.summary() == "Bulk add: 2 created (2 approved), 3 skipped, 3 failed."


def test_activation_failures_leave_unapproved_stages():
    report = bulk_add_stages(["zebra", "apple"], approve=True)  # there is no dictionary
    assert report.created == [] and report.failed == []
    assert [word for word, _ in report.activation_failed] == ["zebra", "apple"]
    assert "no active dictionary" in report.activation_failed[0][1]
    assert report.has_problems is True
    assert "2 created but not approved" in report.summary()
    stages = StageLevel.objects.all()
    assert stages.count() == 2
    for stage in stages:
        assert stage.is_approved is False
        assert stage.pipeline_status == PipelineStatus.FAILED


def test_the_difficulty_is_applied(ref):
    bulk_add_stages(["zebra"], approve=False, difficulty="hard")
    assert StageLevel.objects.get().difficulty_tag == "hard"


def test_the_approver_is_recorded(ref):
    admin = UserFactory()
    bulk_add_stages(["zebra"], approve=True, approved_by=admin)
    assert StageLevel.objects.get().approved_by == admin


def test_existing_words_are_reused_unchanged(ref):
    WordFactory(text="ocean", source=Word.Source.SEED_REFERENCE)
    bulk_add_stages(["ocean"], approve=False)
    word = Word.objects.get(text="ocean")
    assert word.source == Word.Source.SEED_REFERENCE
    assert StageLevel.objects.get().word == word


def test_new_words_are_created_with_the_admin_source(ref):
    bulk_add_stages(["zebra"], approve=False)
    assert Word.objects.get(text="zebra").source == Word.Source.ADMIN


def test_an_empty_list_creates_nothing(ref):
    report = bulk_add_stages(["", "  ", "# nothing"], approve=True)
    assert report.created == report.skipped == report.failed == []
    assert report.summary() == "Bulk add: 0 created."
    assert not StageLevel.objects.exists()
