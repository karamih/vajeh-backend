from collections.abc import Sequence
from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class Embedder(Protocol):
    key: str  # model_key stored with every vector, e.g. "minilm-l6-v2"
    dim: int  # vector size, e.g. 384
    provider: str  # WordEmbedding.provider value: local_sbert | hf_inference | fake

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalized vectors, in input order."""
        ...
