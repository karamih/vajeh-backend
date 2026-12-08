from django.conf import settings

from apps.core.exceptions import WordNotFound
from apps.embeddings.service import embed_words
from apps.words.models import Word, WordEmbedding


def get_or_create_admin_word(text: str) -> Word:
    """Word row for an already-normalized text; created with source='admin' if missing."""
    word, _ = Word.objects.get_or_create(text=text, defaults={"source": Word.Source.ADMIN})
    return word


def is_word_blocked(text: str) -> bool:
    return Word.objects.filter(text=text, is_blocked=True).exists()


def get_or_embed_word(
    normalized: str, *, context: str = "guess"
) -> tuple[Word, WordEmbedding, bool]:
    """Resolve a normalized guess to (word, embedding, cache_hit) (spec 2.1).

    A word that is missing from the dictionary or blocked raises WordNotFound WITHOUT any
    embedder call. A known word without a vector is embedded once and cached. The vector
    column stays deferred: ranking compares vectors in SQL, never in Python.
    """
    word = Word.objects.filter(text=normalized).first()
    if word is None or word.is_blocked:
        raise WordNotFound()
    lookup = WordEmbedding.objects.filter(word=word, model_key=settings.EMBEDDING_MODEL_KEY)
    embedding = lookup.defer("vector").first()
    if embedding is not None:
        return word, embedding, True
    embed_words([word], context)
    return word, lookup.defer("vector").get(), False
