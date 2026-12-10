import pytest

from apps.puzzles.services import approved_target_words
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_only_approved_puzzles_count():
    stage = StageLevelFactory(is_approved=True)
    daily = DailyChallengeFactory(is_approved=True)
    StageLevelFactory(is_approved=False)
    DailyChallengeFactory(is_approved=False)
    assert {word.pk for word in approved_target_words()} == {stage.word_id, daily.word_id}


def test_a_word_used_twice_appears_once():
    shared = WordFactory()
    StageLevelFactory(word=shared, is_approved=True)
    DailyChallengeFactory(word=shared, is_approved=True)
    assert approved_target_words() == [shared]


def test_words_are_ordered_by_text():
    for text in ("zebra", "apple", "mango"):
        StageLevelFactory(word=WordFactory(text=text), is_approved=True)
    assert [word.text for word in approved_target_words()] == ["apple", "mango", "zebra"]


def test_no_approved_puzzles_gives_an_empty_list():
    StageLevelFactory(is_approved=False)
    assert approved_target_words() == []
