import math
from dataclasses import dataclass

from django.conf import settings

from apps.words.models import DictionaryVersion, Word, WordEmbedding
from apps.words.tests.factories import DictionaryVersionFactory, alpha


def angle_vector(theta: float) -> list[float]:
    """Unit vector at angle theta in the first two dimensions."""
    vector = [0.0] * settings.EMBEDDING_DIM
    vector[0] = math.cos(theta)
    vector[1] = math.sin(theta)
    return vector


@dataclass
class ReferenceSet:
    """words[k] sits at angle k * step. With words[0] as target, words[k] has rank k + 1."""

    words: list[Word]
    version: DictionaryVersion
    step: float


def make_reference_set(
    n: int = 40, *, step: float = 0.07, active: bool = True, prefix: str = "r"
) -> ReferenceSet:
    """n reference words with embeddings and a DictionaryVersion (active by default)."""
    version = DictionaryVersionFactory(is_active=active, ref_word_count=n)
    words = Word.objects.bulk_create(
        [
            Word(text=f"{prefix}{alpha(k)}", source=Word.Source.SEED_REFERENCE, is_reference=True)
            for k in range(n)
        ]
    )
    WordEmbedding.objects.bulk_create(
        [
            WordEmbedding(
                word=word,
                model_key=settings.EMBEDDING_MODEL_KEY,
                vector=angle_vector(k * step),
                provider="fake",
            )
            for k, word in enumerate(words)
        ]
    )
    return ReferenceSet(words=words, version=version, step=step)


def make_word(text: str, theta: float, *, is_reference: bool = False) -> Word:
    """One word (with a vector at angle theta); not part of the reference set by default."""
    word = Word.objects.create(text=text, source=Word.Source.ADMIN, is_reference=is_reference)
    WordEmbedding.objects.create(
        word=word,
        model_key=settings.EMBEDDING_MODEL_KEY,
        vector=angle_vector(theta),
        provider="fake",
    )
    return word
