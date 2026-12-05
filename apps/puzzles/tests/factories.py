import datetime

import factory

from apps.puzzles.models import DailyChallenge, StageLevel
from apps.words.tests.factories import WordFactory


class DailyChallengeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DailyChallenge

    date = factory.Sequence(lambda n: datetime.date(2026, 1, 1) + datetime.timedelta(days=n))
    word = factory.SubFactory(WordFactory)


class StageLevelFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StageLevel

    word = factory.SubFactory(WordFactory)
    number = None
