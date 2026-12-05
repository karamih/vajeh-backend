import pytest

from apps.words.models import Word
from apps.words.services import get_or_create_admin_word, is_word_blocked
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_creates_a_missing_word_with_admin_source():
    word = get_or_create_admin_word("ocean")
    assert word.text == "ocean"
    assert word.source == Word.Source.ADMIN


def test_reuses_an_existing_word_without_changing_it():
    existing = WordFactory(text="ocean", source=Word.Source.SEED_REFERENCE, is_reference=True)
    word = get_or_create_admin_word("ocean")
    assert word.pk == existing.pk
    assert word.source == Word.Source.SEED_REFERENCE
    assert Word.objects.filter(text="ocean").count() == 1


def test_is_word_blocked():
    WordFactory(text="blocked", is_blocked=True)
    WordFactory(text="allowed")
    assert is_word_blocked("blocked") is True
    assert is_word_blocked("allowed") is False
    assert is_word_blocked("missing") is False
