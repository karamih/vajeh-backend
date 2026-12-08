import hashlib
from collections.abc import Sequence

import numpy as np
from django.conf import settings


class FakeEmbedder:
    """Deterministic hash-seeded unit vectors for tests. Not semantic.

    `calls` records every batch of texts, so tests can assert how often the provider was hit.
    """

    provider = "fake"

    def __init__(self) -> None:
        self.key = settings.EMBEDDING_MODEL_KEY
        self.dim = settings.EMBEDDING_DIM
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        batch = list(texts)
        self.calls.append(batch)
        if not batch:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.stack([self._vector(text) for text in batch])

    def _vector(self, text: str) -> np.ndarray:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
        vector = np.random.default_rng(seed).standard_normal(self.dim).astype(np.float32)
        return vector / np.linalg.norm(vector)
