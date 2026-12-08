import logging
import time
from collections.abc import Iterable

import numpy as np
from django.conf import settings

from apps.core.exceptions import EmbeddingModelMismatch, EmbeddingUnavailable
from apps.embeddings.base import Embedder
from apps.embeddings.exceptions import EmbeddingProviderError
from apps.embeddings.models import EmbeddingCallLog
from apps.embeddings.registry import get_embedder
from apps.words.models import DictionaryVersion, Word, WordEmbedding

logger = logging.getLogger(__name__)
VALID_CONTEXTS = frozenset(EmbeddingCallLog.Context.values)


def embed_words(words: Iterable[Word], context: str) -> int:
    """Embed the words that have no vector under the active model key. Returns how many.

    Words already embedded never reach the provider. Every provider call is logged to
    EmbeddingCallLog. Raises EmbeddingModelMismatch when the embedder, the settings and the
    active dictionary disagree about the model, and EmbeddingUnavailable when the provider
    fails (a failure row is logged first).
    """
    if context not in VALID_CONTEXTS:
        raise ValueError(f"unknown embedding context {context!r}")
    unique = {word.pk: word for word in words}
    if not unique:
        return 0
    _ensure_dictionary_matches()
    model_key = settings.EMBEDDING_MODEL_KEY
    existing = set(
        WordEmbedding.objects.filter(word_id__in=unique, model_key=model_key).values_list(
            "word_id", flat=True
        )
    )
    missing = [word for pk, word in unique.items() if pk not in existing]
    if not missing:
        return 0  # fully cached: the provider is never touched

    embedder = get_embedder()
    _ensure_embedder_matches(embedder)
    size = max(1, settings.EMBEDDING_BATCH_SIZE)
    for start in range(0, len(missing), size):
        _embed_batch(embedder, missing[start : start + size], context)
    return len(missing)


def _ensure_dictionary_matches() -> None:
    active = (
        DictionaryVersion.objects.filter(is_active=True).values_list("model_key", flat=True).first()
    )
    if active is not None and active != settings.EMBEDDING_MODEL_KEY:
        raise EmbeddingModelMismatch(
            details={"dictionary_model": active, "configured_model": settings.EMBEDDING_MODEL_KEY}
        )


def _ensure_embedder_matches(embedder: Embedder) -> None:
    if embedder.key != settings.EMBEDDING_MODEL_KEY or embedder.dim != settings.EMBEDDING_DIM:
        raise EmbeddingModelMismatch(
            details={
                "embedder": f"{embedder.key}/{embedder.dim}",
                "configured": f"{settings.EMBEDDING_MODEL_KEY}/{settings.EMBEDDING_DIM}",
            }
        )


def _embed_batch(embedder: Embedder, batch: list[Word], context: str) -> None:
    texts = [word.text for word in batch]
    started = time.perf_counter()
    try:
        vectors = _validated(embedder.embed(texts), len(texts), embedder.dim)
    except Exception as exc:
        _log_call(embedder, len(texts), started, context, success=False, error=str(exc))
        logger.exception("embedding call failed (provider=%s)", embedder.provider)
        raise EmbeddingUnavailable() from exc
    _log_call(embedder, len(texts), started, context, success=True)
    WordEmbedding.objects.bulk_create(
        [
            WordEmbedding(
                word=word,
                model_key=settings.EMBEDDING_MODEL_KEY,
                vector=vectors[index].tolist(),
                provider=embedder.provider,
            )
            for index, word in enumerate(batch)
        ],
        ignore_conflicts=True,  # a concurrent request may have embedded the same word
    )


def _validated(raw: object, count: int, dim: int) -> np.ndarray:
    """Enforce the provider contract and the L2-normalization invariant."""
    array = np.asarray(raw, dtype=np.float32)
    if array.shape != (count, dim):
        raise EmbeddingProviderError(f"expected shape {(count, dim)}, got {array.shape}")
    norms = np.linalg.norm(array, axis=1)
    if not np.all(np.isfinite(array)) or np.any(norms < 1e-6):
        raise EmbeddingProviderError("provider returned invalid vectors")
    return array / norms[:, None]


def _log_call(
    embedder: Embedder,
    batch_size: int,
    started: float,
    context: str,
    *,
    success: bool,
    error: str = "",
) -> None:
    EmbeddingCallLog.objects.create(
        provider=embedder.provider,
        model_key=settings.EMBEDDING_MODEL_KEY,
        batch_size=batch_size,
        latency_ms=int((time.perf_counter() - started) * 1000),
        success=success,
        error=error[:500],
        context=context,
    )
