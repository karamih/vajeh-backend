import struct

import factory
from django.conf import settings

from apps.ranking.models import TargetIndex
from apps.words.tests.factories import DictionaryVersionFactory, WordFactory


def pack_ids(ids: list[int]) -> bytes:
    """int32 little-endian."""
    return struct.pack(f"<{len(ids)}i", *ids)


def pack_sims(sims: list[float]) -> bytes:
    """float32 little-endian."""
    return struct.pack(f"<{len(sims)}f", *sims)


class TargetIndexFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TargetIndex

    word = factory.SubFactory(WordFactory)
    dictionary_version = factory.SubFactory(DictionaryVersionFactory)
    model_key = factory.LazyFunction(lambda: settings.EMBEDDING_MODEL_KEY)
    ref_count = 3
    word_ids = factory.LazyFunction(lambda: pack_ids([1, 2, 3]))
    sims = factory.LazyFunction(lambda: pack_sims([1.0, 0.5, 0.25]))
