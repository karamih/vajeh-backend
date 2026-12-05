import random

import factory
from django.conf import settings

from apps.words.models import DictionaryVersion, Word, WordEmbedding


def alpha(n: int) -> str:
    """0 -> 'a', 25 -> 'z', 26 -> 'aa' ... (letters only, valid for Word.text)."""
    n += 1
    chars: list[str] = []
    while n > 0:
        n, remainder = divmod(n - 1, 26)
        chars.append(chr(97 + remainder))
    return "".join(reversed(chars))


def unit_vector(seed: int, dim: int | None = None) -> list[float]:
    """Deterministic L2-normalized vector (pure Python, no numpy needed)."""
    dim = dim or settings.EMBEDDING_DIM
    rng = random.Random(seed)
    values = [rng.gauss(0, 1) for _ in range(dim)]
    norm = sum(v * v for v in values) ** 0.5
    return [v / norm for v in values]


class WordFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Word

    text = factory.Sequence(lambda n: f"word{alpha(n)}")
    source = Word.Source.SEED_VALID


class WordEmbeddingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WordEmbedding

    word = factory.SubFactory(WordFactory)
    model_key = factory.LazyFunction(lambda: settings.EMBEDDING_MODEL_KEY)
    vector = factory.Sequence(lambda n: unit_vector(n))
    provider = WordEmbedding.Provider.FAKE


class DictionaryVersionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DictionaryVersion

    name = factory.Sequence(lambda n: f"v{n + 1}")
    model_key = factory.LazyFunction(lambda: settings.EMBEDDING_MODEL_KEY)
    ref_word_count = 50
    checksum = factory.Sequence(lambda n: f"{n:064x}")
    is_active = False
