import struct

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.ranking.models import TargetIndex
from apps.ranking.tests.factories import TargetIndexFactory, pack_ids, pack_sims
from apps.words.tests.factories import DictionaryVersionFactory, WordFactory

pytestmark = pytest.mark.django_db


def test_binary_fields_roundtrip():
    index = TargetIndexFactory(
        word_ids=pack_ids([7, 3, 9]),
        sims=pack_sims([1.0, 0.5, 0.25]),
        ref_count=3,
    )
    fresh = TargetIndex.objects.get(pk=index.pk)
    assert struct.unpack("<3i", bytes(fresh.word_ids)) == (7, 3, 9)
    assert struct.unpack("<3f", bytes(fresh.sims)) == (1.0, 0.5, 0.25)


def test_one_index_per_word():
    word = WordFactory()
    TargetIndexFactory(word=word)
    with pytest.raises(IntegrityError), transaction.atomic():
        TargetIndexFactory(word=word)


def test_stale_when_dictionary_is_inactive():
    version = DictionaryVersionFactory(is_active=True)
    index = TargetIndexFactory(dictionary_version=version)
    assert index.is_stale is False
    version.is_active = False
    version.save()
    index.refresh_from_db()
    assert index.is_stale is True


def test_dictionary_version_cannot_be_deleted_while_indexed():
    index = TargetIndexFactory()
    with pytest.raises(ProtectedError):
        index.dictionary_version.delete()


def test_deleting_word_deletes_its_index():
    index = TargetIndexFactory()
    index.word.delete()
    assert TargetIndex.objects.count() == 0
