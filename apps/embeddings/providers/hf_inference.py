import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx
import numpy as np
from django.conf import settings

from apps.embeddings.exceptions import EmbeddingProviderError

RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


class HfInferenceEmbedder:
    """The same model through the Hugging Face Inference API (optional fallback provider)."""

    provider = "hf_inference"

    def __init__(
        self,
        *,
        url: str | None = None,
        token: str | None = None,
        timeout: float | None = None,
        max_retries: int = 3,
        backoff_s: float = 0.5,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.key = settings.EMBEDDING_MODEL_KEY
        self.dim = settings.EMBEDDING_DIM
        self.url = url or settings.HF_INFERENCE_URL
        self.token = settings.HF_TOKEN if token is None else token
        self.max_retries = max(1, max_retries)
        self.backoff_s = backoff_s
        self._sleep = sleep
        self._client = client or httpx.Client(timeout=timeout or settings.HF_TIMEOUT_S)

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        batch = list(texts)
        if not batch:
            return np.zeros((0, self.dim), dtype=np.float32)
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        failure = "no attempt was made"
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._client.post(self.url, json={"inputs": batch}, headers=headers)
            except httpx.TransportError as exc:  # timeouts, connection errors
                failure = f"transport error: {exc}"
            else:
                if response.status_code == 200:
                    return self._parse(response, len(batch))
                failure = f"HTTP {response.status_code}: {response.text[:200]}"
                if response.status_code not in RETRYABLE_STATUSES:
                    raise EmbeddingProviderError(failure)
            if attempt < self.max_retries:
                self._sleep(self.backoff_s * 2 ** (attempt - 1))
        raise EmbeddingProviderError(
            f"HF Inference failed after {self.max_retries} attempts: {failure}"
        )

    def _parse(self, response: httpx.Response, count: int) -> np.ndarray:
        try:
            data: Any = response.json()
            array = np.asarray(data, dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise EmbeddingProviderError("unreadable embedding payload") from exc
        if array.ndim == 1 and count == 1:
            array = array.reshape(1, -1)
        if array.shape != (count, self.dim):
            raise EmbeddingProviderError(
                f"unexpected embedding shape {array.shape}, expected {(count, self.dim)}"
            )
        norms = np.linalg.norm(array, axis=1)
        if not np.all(np.isfinite(array)) or np.any(norms < 1e-6):
            raise EmbeddingProviderError("embedding payload contains invalid vectors")
        return array / norms[:, None]
