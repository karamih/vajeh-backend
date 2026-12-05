import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.game.models import Guess
from apps.game.tests.factories import GuessFactory, StageSessionFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_defaults():
    guess = GuessFactory()
    assert guess.source == Guess.Source.GUESS
    assert guess.is_new_best is False
    assert guess.is_win is False
    assert guess.embedding_cache_hit is False
    assert guess.created_at is not None


def test_one_guess_per_word_per_session():
    first = GuessFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        GuessFactory(session=first.session, word=first.word)


def test_same_word_in_different_sessions_is_allowed():
    word = WordFactory()
    GuessFactory(word=word)
    GuessFactory(word=word)


def test_rank_must_be_at_least_one():
    with pytest.raises(IntegrityError), transaction.atomic():
        GuessFactory(rank=0)


@pytest.mark.parametrize("proximity", [-0.1, 1.1])
def test_proximity_must_be_between_zero_and_one(proximity):
    with pytest.raises(IntegrityError), transaction.atomic():
        GuessFactory(proximity=proximity)


@pytest.mark.parametrize("proximity", [0.0, 0.42, 1.0])
def test_valid_proximity_accepted(proximity):
    assert GuessFactory(proximity=proximity).proximity == proximity


def test_hint_source():
    assert GuessFactory(source=Guess.Source.HINT).source == "hint"


def test_guesses_are_reachable_from_the_session():
    session = StageSessionFactory()
    GuessFactory(session=session)
    GuessFactory(session=session)
    assert session.guesses.count() == 2


def test_deleting_session_deletes_its_guesses():
    guess = GuessFactory()
    guess.session.delete()
    assert not Guess.objects.filter(pk=guess.pk).exists()


def test_guessed_word_cannot_be_deleted():
    guess = GuessFactory()
    with pytest.raises(ProtectedError):
        guess.word.delete()
