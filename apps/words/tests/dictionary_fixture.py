import hashlib
import json
from pathlib import Path

import numpy as np
from django.conf import settings

from apps.words.tests.factories import alpha


def fake_matrix(words: list[str], dim: int) -> np.ndarray:
    rows = []
    for text in words:
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")
        vector = np.random.default_rng(seed).standard_normal(dim).astype(np.float32)
        rows.append(vector / np.linalg.norm(vector))
    return np.stack(rows)


def make_dictionary(
    directory: Path,
    *,
    count: int = 50,
    prefix: str = "w",
    words: list[str] | None = None,
    dim: int | None = None,
    model_key: str | None = None,
    scale: float = 1.0,
    meta_overrides: dict | None = None,
) -> list[str]:
    """Write words.txt, embeddings.f32.npy, meta.json and SHA256SUMS. Returns the words."""
    directory.mkdir(parents=True, exist_ok=True)
    words = words if words is not None else [f"{prefix}{alpha(i)}" for i in range(count)]
    dim = dim or settings.EMBEDDING_DIM
    matrix = (fake_matrix(words, dim) * scale).astype(np.float32)

    (directory / "words.txt").write_text("\n".join(words) + "\n", encoding="utf-8")
    np.save(directory / "embeddings.f32.npy", matrix)
    meta = {
        "model_key": model_key or settings.EMBEDDING_MODEL_KEY,
        "model_id": "test/model",
        "dim": dim,
        "count": len(words),
        "normalized": True,
        "created_at": "2026-12-05T00:00:00+00:00",
        "script_version": "test",
        "source_file_sha256": "0" * 64,
    }
    meta.update(meta_overrides or {})
    (directory / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    lines = []
    for name in ("words.txt", "embeddings.f32.npy", "meta.json"):
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        lines.append(f"{digest}  {name}\n")
    (directory / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
    return words
