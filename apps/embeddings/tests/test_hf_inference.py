import httpx
import numpy as np
import pytest
from django.conf import settings

from apps.embeddings.exceptions import EmbeddingProviderError
from apps.embeddings.providers.hf_inference import HfInferenceEmbedder


def good_payload(count: int):
    return np.ones((count, settings.EMBEDDING_DIM)).tolist()


def make(handler, **kwargs) -> HfInferenceEmbedder:
    return HfInferenceEmbedder(
        url="https://hf.test/embed",
        token="secret-token",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda seconds: None,
        **kwargs,
    )


def test_sends_inputs_and_bearer_token():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(200, json=good_payload(2))

    make(handler).embed(["ocean", "sea"])
    assert seen["auth"] == "Bearer secret-token"
    assert b'"inputs"' in seen["body"]
    assert b"ocean" in seen["body"]


def test_retries_on_server_errors_then_succeeds():
    attempts = []

    def handler(request):
        attempts.append(1)
        if len(attempts) < 3:
            return httpx.Response(503, text="model loading")
        return httpx.Response(200, json=good_payload(1))

    vectors = make(handler).embed(["ocean"])
    assert len(attempts) == 3
    assert vectors.shape == (1, settings.EMBEDDING_DIM)


def test_retries_on_timeouts():
    attempts = []

    def handler(request):
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectTimeout("timed out")
        return httpx.Response(200, json=good_payload(1))

    make(handler).embed(["ocean"])
    assert len(attempts) == 2


def test_gives_up_after_max_retries():
    attempts = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(503, text="busy")

    with pytest.raises(EmbeddingProviderError, match="after 3 attempts"):
        make(handler, max_retries=3).embed(["ocean"])
    assert len(attempts) == 3


def test_client_errors_are_not_retried():
    attempts = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(401, text="bad token")

    with pytest.raises(EmbeddingProviderError, match="401"):
        make(handler).embed(["ocean"])
    assert len(attempts) == 1


@pytest.mark.parametrize(
    "payload",
    [
        [[1.0, 2.0]],  # wrong dimension
        {"error": "model is loading"},  # error object with a 200 status
        [[[1.0] * 384]],  # token-level (3D) output instead of pooled
        [[0.0] * 384],  # zero vector
    ],
    ids=["wrong_dim", "error_object", "token_level", "zero_vector"],
)
def test_invalid_payloads_are_rejected(payload):
    with pytest.raises(EmbeddingProviderError):
        make(lambda request: httpx.Response(200, json=payload)).embed(["ocean"])


def test_non_json_body_is_rejected():
    with pytest.raises(EmbeddingProviderError):
        make(lambda request: httpx.Response(200, text="<html>oops</html>")).embed(["ocean"])
