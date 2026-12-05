import factory

from apps.game.models import GameSession, Guess, InvalidGuess
from apps.players.tests.factories import PlayerFactory
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.words.tests.factories import WordFactory


class DailySessionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = GameSession

    player = factory.SubFactory(PlayerFactory)
    mode = GameSession.Mode.DAILY
    daily = factory.SubFactory(DailyChallengeFactory)
    word = factory.SelfAttribute("daily.word")
    was_guest = True


class StageSessionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = GameSession

    player = factory.SubFactory(PlayerFactory)
    mode = GameSession.Mode.STAGE
    stage = factory.SubFactory(StageLevelFactory)
    word = factory.SelfAttribute("stage.word")
    attempt_number = 1
    was_guest = True


class GuessFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Guess

    session = factory.SubFactory(StageSessionFactory)
    player = factory.SelfAttribute("session.player")
    word = factory.SubFactory(WordFactory)
    raw_text = factory.LazyAttribute(lambda o: o.word.text)
    index_in_session = factory.Sequence(lambda n: n + 1)
    rank = factory.Sequence(lambda n: n + 2)
    similarity = 0.5
    proximity = 0.5


class InvalidGuessFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = InvalidGuess

    player = factory.SubFactory(PlayerFactory)
    raw_text = "zzzzq"
    normalized = "zzzzq"
    reason = InvalidGuess.Reason.NOT_FOUND
