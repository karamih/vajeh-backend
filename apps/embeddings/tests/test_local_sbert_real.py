import numpy as np
import pytest

pytest.importorskip("sentence_transformers")

from apps.embeddings.providers.local_sbert import LocalSbertEmbedder  # noqa: E402

pytestmark = pytest.mark.real_model


@pytest.fixture(scope="module")
def embedder() -> LocalSbertEmbedder:
    return LocalSbertEmbedder()


def test_shape_and_normalization(embedder):
    vectors = embedder.embed(["ocean", "sea"])
    assert vectors.shape == (2, 384)
    assert vectors.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4)


def test_related_words_are_closer_than_unrelated_ones(embedder):
    ocean, sea, xylophone = embedder.embed(["ocean", "sea", "xylophone"])
    assert float(ocean @ sea) > float(ocean @ xylophone)


def test_batching_does_not_change_vectors(embedder):
    alone = embedder.embed(["ocean"])[0]
    in_batch = embedder.embed(["ocean", "a much longer second text"])[0]
    np.testing.assert_allclose(alone, in_batch, atol=1e-4)


def test_model_is_loaded_once_and_shared(embedder):
    other = LocalSbertEmbedder()
    assert other._model() is embedder._model()
