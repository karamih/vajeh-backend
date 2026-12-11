from django.conf import settings

from apps.core.exceptions import WordNotFound
from apps.embeddings.service import embed_words
from apps.words.models import Word, WordEmbedding


class UnknownWord(WordNotFound):
    """WordNotFound that remembers why (for the InvalidGuess log).

    The client only ever sees `word_not_found`: the reason is never serialized.
    """

    def __init__(self, reason: str):
        super().__init__()
        self.reason = reason  # "not_found" | "blocked"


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

    A word that is missing from the dictionary or blocked raises UnknownWord (a WordNotFound)
    WITHOUT any embedder call. A known word without a vector is embedded once and cached.
    The vector column stays deferred: ranking compares vectors in SQL, never in Python.
    The common case (a cached word) costs a single query.
    """
    key = settings.EMBEDDING_MODEL_KEY
    embedding = (
        WordEmbedding.objects.select_related("word")
        .defer("vector")
        .filter(word__text=normalized, model_key=key)
        .first()
    )
    if embedding is not None:
        if embedding.word.is_blocked:
            raise UnknownWord("blocked")
        return embedding.word, embedding, True

    word = Word.objects.filter(text=normalized).first()
    if word is None:
        raise UnknownWord("not_found")
    if word.is_blocked:
        raise UnknownWord("blocked")
    embed_words([word], context)
    embedding = WordEmbedding.objects.defer("vector").get(word=word, model_key=key)
    return word, embedding, False
