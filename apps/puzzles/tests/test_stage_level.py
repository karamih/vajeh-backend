import pytest
from django.db import IntegrityError, transaction

from apps.accounts.tests.factories import UserFactory
from apps.puzzles.models import StageLevel
from apps.puzzles.tests.factories import StageLevelFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_number_is_unassigned_by_default():
    stage = StageLevelFactory()
    assert stage.number is None
    assert stage.difficulty_tag is not None


def test_many_unnumbered_stages_allowed():
    StageLevelFactory()
    StageLevelFactory()
    assert StageLevel.objects.filter(number__isnull=True).count() == 2


def test_number_is_unique():
    StageLevelFactory(number=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        StageLevelFactory(number=1)


def test_number_must_be_positive():
    with pytest.raises(IntegrityError), transaction.atomic():
        StageLevelFactory(number=0)


def test_same_word_may_appear_in_many_stages():
    word = WordFactory()
    StageLevelFactory(word=word, number=1)
    StageLevelFactory(word=word, number=2)


def test_ordering_by_number():
    StageLevelFactory(number=2)
    StageLevelFactory(number=1)
    assert [s.number for s in StageLevel.objects.filter(number__isnull=False)] == [1, 2]


def test_deleting_approver_keeps_the_puzzle():
    admin = UserFactory()
    stage = StageLevelFactory(approved_by=admin)
    admin.delete()
    stage.refresh_from_db()
    assert stage.approved_by is None
