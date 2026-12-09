"""Checks that the runtime embedder reproduces the imported dictionary vectors.

Run from vajeh-backend (needs the embedder group and an imported dictionary):
    uv run --group embedder python tools/embedding_builder/check_runtime_parity.py
A guess typed by a player is embedded at runtime and compared with imported vectors, so both
must live in the same vector space (cosine >= 0.999, 02-ARCHITECTURE section 3).
"""

import os
import sys
from pathlib import Path

import django
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from django.conf import settings  # noqa: E402

from apps.embeddings.registry import get_embedder  # noqa: E402
from apps.words.models import WordEmbedding  # noqa: E402

SAMPLES = ["ocean", "king", "happy", "table", "music", "green", "run", "quickly"]
THRESHOLD = 0.999


def main() -> int:
    rows = WordEmbedding.objects.filter(
        model_key=settings.EMBEDDING_MODEL_KEY, word__text__in=SAMPLES
    ).select_related("word")
    stored = {row.word.text: np.asarray(row.vector, dtype=np.float32) for row in rows}
    words = [word for word in SAMPLES if word in stored]
    if not words:
        print("no sample word found in the database: import the dictionary first")
        return 2
    live = get_embedder().embed(words)
    worst = 1.0
    for word, vector in zip(words, live, strict=True):
        cosine = float(np.dot(vector, stored[word]))
        worst = min(worst, cosine)
        print(f"{word:<10} cosine {cosine:.6f}")
    ok = worst >= THRESHOLD
    print(f"worst {worst:.6f} -> {'OK' if ok else 'FAIL'} (threshold {THRESHOLD})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
