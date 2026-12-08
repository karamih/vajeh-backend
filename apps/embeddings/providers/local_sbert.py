import threading
from collections.abc import Sequence
from typing import Any

import numpy as np
from django.conf import settings

from apps.embeddings.exceptions import EmbeddingProviderError


class LocalSbertEmbedder:
    """sentence-transformers on CPU. The model loads lazily, once per process.

    Requires the `embedder` dependency group. The bare lowercase word is embedded with no
    prompt template (D-017), exactly like the offline dictionary builder.
    """

    provider = "local_sbert"

    _lock = threading.RLock()  # guards model loading and encoding
    _models: dict[str, Any] = {}

    def __init__(self) -> None:
        self.key = settings.EMBEDDING_MODEL_KEY
        self.dim = settings.EMBEDDING_DIM
        self.model_id = settings.EMBEDDING_MODEL_ID

    def _model(self) -> Any:
        with self._lock:
            model = self._models.get(self.model_id)
            if model is None:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(self.model_id, device="cpu")
                self._models[self.model_id] = model
            return model

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        batch = list(texts)
        if not batch:
            return np.zeros((0, self.dim), dtype=np.float32)
        with self._lock:
            vectors = self._model().encode(
                batch,
                batch_size=settings.EMBEDDING_BATCH_SIZE,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        array = np.asarray(vectors, dtype=np.float32)
        if array.shape != (len(batch), self.dim):
            raise EmbeddingProviderError(
                f"model {self.model_id!r} returned shape {array.shape}, "
                f"expected {(len(batch), self.dim)}"
            )
        return array
