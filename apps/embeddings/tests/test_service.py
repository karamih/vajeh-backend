import numpy as np
import pytest

from apps.core.exceptions import EmbeddingModelMismatch, EmbeddingUnavailable
from apps.embeddings.models import EmbeddingCallLog
from apps.embeddings.service import embed_words
from apps.words.models import WordEmbedding
from apps.words.tests.factories import DictionaryVersionFactory, WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db

MODEL_KEY = "fake-v1"  # config.settings.test


def stored(word) -> np.ndarray:
    return np.asarray(WordEmbedding.objects.get(word=word, model_key=MODEL_KEY).vector)


def test_embeds_missing_words_and_stores_normalized_vectors(fake_embedder):
    ocean, sea = WordFactory(text="ocean"), WordFactory(text="sea")
    assert embed_words([ocean, sea], "guess") == 2
    assert fake_embedder.calls == [["ocean", "sea"]]
    for word in (ocean, sea):
        embedding = WordEmbedding.objects.get(word=word)
        assert embedding.provider == "fake"
        assert embedding.model_key == MODEL_KEY
        assert np.linalg.norm(stored(word)) == pytest.approx(1.0, abs=1e-5)
    np.testing.assert_allclose(stored(ocean), fake_embedder.embed(["ocean"])[0], atol=1e-6)


def test_second_call_makes_no_provider_calls(fake_embedder):
    word = WordFactory()
    embed_words([word], "guess")
    assert embed_words([word], "guess") == 0
    assert len(fake_embedder.calls) == 1
    assert EmbeddingCallLog.objects.count() == 1


def test_only_missing_words_are_sent(fake_embedder):
    known = WordFactory(text="ocean")
    new = WordFactory(text="river")
    embed_words([known], "guess")
    fake_embedder.calls.clear()
    assert embed_words([known, new], "guess") == 1
    assert fake_embedder.calls == [["river"]]


def test_duplicates_in_the_input_are_embedded_once(fake_embedder):
    word = WordFactory(text="ocean")
    assert embed_words([word, word, word], "guess") == 1
    assert fake_embedder.calls == [["ocean"]]


def test_empty_input_does_nothing(fake_embedder):
    assert embed_words([], "guess") == 0
    assert fake_embedder.calls == []
    assert EmbeddingCallLog.objects.count() == 0


def test_call_is_logged():
    embed_words([WordFactory(), WordFactory()], "admin_save")
    log = EmbeddingCallLog.objects.get()
    assert log.provider == "fake"
    assert log.model_key == MODEL_KEY
    assert log.batch_size == 2
    assert log.success is True
    assert log.error == ""
    assert log.context == "admin_save"
    assert log.latency_ms >= 0


def test_batches_follow_the_batch_size_setting(fake_embedder, settings):
    settings.EMBEDDING_BATCH_SIZE = 2
    words = [WordFactory() for _ in range(5)]
    embed_words(words, "import")
    assert [len(batch) for batch in fake_embedder.calls] == [2, 2, 1]
    assert EmbeddingCallLog.objects.count() == 3
    assert WordEmbedding.objects.count() == 5


def test_vectors_of_another_model_do_not_count(fake_embedder):
    word = WordFactory()
    WordEmbeddingFactory(word=word, model_key="old-model")
    assert embed_words([word], "guess") == 1
    assert WordEmbedding.objects.filter(word=word).count() == 2


def test_provider_failure_is_logged_and_raised(fake_embedder, monkeypatch):
    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)
    with pytest.raises(EmbeddingUnavailable) as raised:
        embed_words([WordFactory()], "guess")
    assert raised.value.code == "embedding_unavailable"
    assert not WordEmbedding.objects.exists()
    log = EmbeddingCallLog.objects.get()
    assert log.success is False
    assert "model exploded" in log.error


@pytest.mark.parametrize(
    "bad_output",
    [np.zeros((1, 10), dtype=np.float32), np.zeros((1, 384), dtype=np.float32)],
    ids=["wrong_shape", "zero_vector"],
)
def test_invalid_provider_output_is_a_failure(fake_embedder, monkeypatch, bad_output):
    monkeypatch.setattr(fake_embedder, "embed", lambda texts: bad_output)
    with pytest.raises(EmbeddingUnavailable):
        embed_words([WordFactory()], "guess")
    assert not WordEmbedding.objects.exists()
    assert EmbeddingCallLog.objects.get().success is False


def test_embedder_built_for_another_model_is_rejected(fake_embedder, settings):
    # The embedder instance keeps the key it was built with; the setting changes afterwards.
    settings.EMBEDDING_MODEL_KEY = "other-model"
    with pytest.raises(EmbeddingModelMismatch) as raised:
        embed_words([WordFactory()], "guess")
    assert raised.value.code == "embedding_unavailable"
    assert fake_embedder.calls == []


def test_active_dictionary_with_another_model_is_rejected(fake_embedder):
    DictionaryVersionFactory(is_active=True, model_key="some-other-model")
    with pytest.raises(EmbeddingModelMismatch):
        embed_words([WordFactory()], "guess")
    assert fake_embedder.calls == []


def test_active_dictionary_with_the_same_model_is_fine(fake_embedder):
    DictionaryVersionFactory(is_active=True, model_key=MODEL_KEY)
    assert embed_words([WordFactory()], "guess") == 1


def test_unknown_context_is_rejected():
    with pytest.raises(ValueError):
        embed_words([WordFactory()], "nonsense")
