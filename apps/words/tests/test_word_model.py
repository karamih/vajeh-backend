import pytest
from django.db import IntegrityError, transaction

from apps.words.models import Word
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_length_is_generated_from_text():
    word = WordFactory(text="ocean")
    word.refresh_from_db()
    assert word.length == 5


def test_text_is_unique():
    WordFactory(text="ocean")
    with pytest.raises(IntegrityError), transaction.atomic():
        WordFactory(text="ocean")


@pytest.mark.parametrize("bad_text", ["Ocean", "a", "two words", "abc1", "ocean-x"])
def test_text_check_constraint_rejects_bad_values(bad_text):
    with pytest.raises(IntegrityError), transaction.atomic():
        Word.objects.create(text=bad_text, source=Word.Source.ADMIN)


def test_flags_default_to_false():
    word = WordFactory()
    assert word.is_reference is False
    assert word.is_blocked is False


def test_str_is_text():
    assert str(WordFactory(text="ocean")) == "ocean"
