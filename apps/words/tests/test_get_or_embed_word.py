import pytest

from apps.core.exceptions import WordNotFound
from apps.embeddings.models import EmbeddingCallLog
from apps.words.models import WordEmbedding
from apps.words.services import get_or_embed_word
from apps.words.tests.factories import WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db


def test_unknown_word_is_not_found_and_never_reaches_the_embedder(fake_embedder):
    with pytest.raises(WordNotFound):
        get_or_embed_word("zzzzqx")
    assert fake_embedder.calls == []
    assert EmbeddingCallLog.objects.count() == 0


def test_blocked_word_is_not_found_and_never_reaches_the_embedder(fake_embedder):
    WordFactory(text="rudeword", is_blocked=True)
    with pytest.raises(WordNotFound):
        get_or_embed_word("rudeword")
    assert fake_embedder.calls == []


def test_known_word_without_a_vector_is_embedded_exactly_once(fake_embedder):
    word = WordFactory(text="ocean")
    found, embedding, cache_hit = get_or_embed_word("ocean")
    assert found == word
    assert cache_hit is False
    assert embedding.word_id == word.pk
    assert fake_embedder.calls == [["ocean"]]
    assert WordEmbedding.objects.filter(word=word).count() == 1


def test_second_lookup_is_a_cache_hit_with_no_provider_call(fake_embedder):
    WordFactory(text="ocean")
    get_or_embed_word("ocean")
    _, _, cache_hit = get_or_embed_word("ocean")
    assert cache_hit is True
    assert len(fake_embedder.calls) == 1


def test_word_with_a_stored_vector_never_reaches_the_embedder(fake_embedder):
    embedding = WordEmbeddingFactory(word=WordFactory(text="ocean"))
    word, found, cache_hit = get_or_embed_word("ocean")
    assert cache_hit is True
    assert found.pk == embedding.pk
    assert fake_embedder.calls == []


def test_vector_column_is_not_loaded():
    WordFactory(text="ocean")
    _, embedding, _ = get_or_embed_word("ocean")
    assert "vector" in embedding.get_deferred_fields()
