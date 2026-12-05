import datetime

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.puzzles.models import PipelineStatus
from apps.puzzles.tests.factories import DailyChallengeFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_defaults():
    daily = DailyChallengeFactory()
    assert daily.is_approved is False
    assert daily.pipeline_status == PipelineStatus.PENDING
    assert daily.pipeline_error == ""
    assert daily.approved_at is None


def test_number_counts_days_from_epoch(settings):
    settings.DAILY_EPOCH_DATE = datetime.date(2026, 1, 1)
    assert DailyChallengeFactory(date=datetime.date(2026, 1, 1)).number == 1
    assert DailyChallengeFactory(date=datetime.date(2026, 1, 10)).number == 10


def test_number_follows_epoch_setting(settings):
    settings.DAILY_EPOCH_DATE = datetime.date(2025, 12, 31)
    assert DailyChallengeFactory(date=datetime.date(2026, 1, 1)).number == 2


def test_date_is_unique():
    DailyChallengeFactory(date=datetime.date(2026, 3, 1))
    with pytest.raises(IntegrityError), transaction.atomic():
        DailyChallengeFactory(date=datetime.date(2026, 3, 1))


def test_same_word_may_be_daily_on_different_dates():
    word = WordFactory()
    DailyChallengeFactory(word=word)
    DailyChallengeFactory(word=word)


def test_word_cannot_be_deleted_while_used():
    daily = DailyChallengeFactory()
    with pytest.raises(ProtectedError):
        daily.word.delete()
