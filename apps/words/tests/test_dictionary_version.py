import pytest
from django.db import IntegrityError, transaction

from apps.words.tests.factories import DictionaryVersionFactory

pytestmark = pytest.mark.django_db


def test_only_one_active_dictionary():
    DictionaryVersionFactory(is_active=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        DictionaryVersionFactory(is_active=True)


def test_many_inactive_dictionaries_allowed():
    DictionaryVersionFactory(is_active=False)
    DictionaryVersionFactory(is_active=False)
    DictionaryVersionFactory(is_active=True)


def test_active_flag_can_be_switched():
    first = DictionaryVersionFactory(is_active=True)
    second = DictionaryVersionFactory(is_active=False)
    first.is_active = False
    first.save()
    second.is_active = True
    second.save()
    second.refresh_from_db()
    assert second.is_active


def test_name_is_unique():
    DictionaryVersionFactory(name="v1")
    with pytest.raises(IntegrityError), transaction.atomic():
        DictionaryVersionFactory(name="v1")
