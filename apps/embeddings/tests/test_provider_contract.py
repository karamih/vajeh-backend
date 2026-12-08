import json
import zlib

import httpx
import numpy as np
import pytest
from django.conf import settings

from apps.embeddings.base import Embedder
from apps.embeddings.providers.fake import FakeEmbedder
from apps.embeddings.providers.hf_inference import HfInferenceEmbedder


def hf_handler(request: httpx.Request) -> httpx.Response:
    """Fake HF API: deterministic per text, deliberately NOT normalized."""
    texts = json.loads(request.content)["inputs"]
    vectors = [
        (np.random.default_rng(zlib.crc32(t.encode())).normal(size=settings.EMBEDDING_DIM) * 3.0)
        .astype(float)
        .tolist()
        for t in texts
    ]
    return httpx.Response(200, json=vectors)


def make_fake() -> Embedder:
    return FakeEmbedder()


def make_hf() -> Embedder:
    return HfInferenceEmbedder(
        url="https://hf.test/embed",
        token="test-token",
        client=httpx.Client(transport=httpx.MockTransport(hf_handler)),
        sleep=lambda seconds: None,
    )


@pytest.fixture(params=[make_fake, make_hf], ids=["fake", "hf_inference"])
def embedder(request) -> Embedder:
    return request.param()


def test_declares_key_dim_and_provider(embedder):
    assert isinstance(embedder, Embedder)
    assert embedder.key == settings.EMBEDDING_MODEL_KEY
    assert embedder.dim == settings.EMBEDDING_DIM
    assert embedder.provider


def test_returns_float32_matrix_of_the_right_shape(embedder):
    vectors = embedder.embed(["ocean", "sea", "mountain"])
    assert vectors.dtype == np.float32
    assert vectors.shape == (3, settings.EMBEDDING_DIM)


def test_vectors_are_l2_normalized(embedder):
    norms = np.linalg.norm(embedder.embed(["ocean", "sea"]), axis=1)
    np.testing.assert_allclose(norms, 1.0, atol=1e-5)


def test_same_text_gives_the_same_vector(embedder):
    first = embedder.embed(["ocean"])
    second = embedder.embed(["ocean"])
    np.testing.assert_allclose(first, second, atol=1e-6)


def test_order_is_preserved_and_batching_does_not_change_vectors(embedder):
    together = embedder.embed(["ocean", "sea"])
    np.testing.assert_allclose(together[0], embedder.embed(["ocean"])[0], atol=1e-6)
    np.testing.assert_allclose(together[1], embedder.embed(["sea"])[0], atol=1e-6)


def test_different_texts_give_different_vectors(embedder):
    vectors = embedder.embed(["ocean", "sea"])
    assert not np.allclose(vectors[0], vectors[1])


def test_empty_input_gives_an_empty_matrix(embedder):
    vectors = embedder.embed([])
    assert vectors.shape == (0, settings.EMBEDDING_DIM)


def test_fake_embedder_records_every_batch():
    embedder = FakeEmbedder()
    embedder.embed(["a", "b"])
    embedder.embed(["c"])
    assert embedder.calls == [["a", "b"], ["c"]]
