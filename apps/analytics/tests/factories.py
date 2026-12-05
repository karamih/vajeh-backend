import factory

from apps.analytics.models import AnalyticsEvent, PuzzleStats, WordStats
from apps.game.models import GameSession
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.words.tests.factories import WordFactory


class AnalyticsEventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = AnalyticsEvent

    name = "session_start"


class WordStatsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WordStats

    word = factory.SubFactory(WordFactory)


class DailyPuzzleStatsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PuzzleStats

    mode = GameSession.Mode.DAILY
    daily = factory.SubFactory(DailyChallengeFactory)


class StagePuzzleStatsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PuzzleStats

    mode = GameSession.Mode.STAGE
    stage = factory.SubFactory(StageLevelFactory)
