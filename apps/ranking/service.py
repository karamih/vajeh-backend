import functools
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from django.conf import settings

from apps.core.exceptions import IndexStale
from apps.ranking.models import TargetIndex
from apps.ranking.similarity import similarity_to_target
from apps.words.models import Word

logger = logging.getLogger(__name__)
INDEX_CACHE_SIZE = 64


@dataclass(frozen=True, eq=False)
class LoadedIndex:
    """A TargetIndex unpacked into numpy arrays (position 0 is the target)."""

    index_id: int
    target_word_id: int
    word_ids: np.ndarray  # int32, similarity DESC
    sims: np.ndarray  # float32, DESC
    neg_sims: np.ndarray = field(init=False, repr=False)  # ascending, for searchsorted

    def __post_init__(self) -> None:
        object.__setattr__(self, "neg_sims", -self.sims)

    @property
    def ref_count(self) -> int:
        return int(self.word_ids.shape[0])


@dataclass(frozen=True)
class GuessRank:
    rank: int
    similarity: float
    proximity: float


def clear_index_cache() -> None:
    _load_arrays.cache_clear()


def get_loaded_index(target_word_id: int) -> LoadedIndex:
    """The target's index, cached. Raises IndexStale when it is missing, stale or corrupt.

    The cheap metadata query (blobs deferred) runs on every call, so an index rebuilt by an
    admin is picked up immediately: the cache key is (index id, built_at).
    """
    meta = (
        TargetIndex.objects.select_related("dictionary_version")
        .defer("word_ids", "sims")
        .filter(word_id=target_word_id)
        .first()
    )
    if meta is None:
        logger.warning("no target index for word %s", target_word_id)
        raise IndexStale()
    if meta.is_stale or meta.model_key != settings.EMBEDDING_MODEL_KEY:
        logger.warning("stale target index %s for word %s", meta.pk, target_word_id)
        raise IndexStale()
    return _load_arrays(meta.pk, meta.built_at)


@functools.lru_cache(maxsize=INDEX_CACHE_SIZE)
def _load_arrays(index_id: int, built_at: datetime) -> LoadedIndex:
    # `built_at` is only part of the cache key: a rebuild changes it and so misses the cache.
    row = TargetIndex.objects.only("word_id", "ref_count", "word_ids", "sims").get(pk=index_id)
    word_ids = np.frombuffer(bytes(row.word_ids), dtype="<i4")
    sims = np.frombuffer(bytes(row.sims), dtype="<f4")
    if (
        word_ids.shape != sims.shape
        or word_ids.shape[0] != row.ref_count
        or row.ref_count == 0
        or not np.all(np.isfinite(sims))
        or np.any(np.diff(sims) > 0)
    ):
        logger.error("corrupt target index %s for word %s", index_id, row.word_id)
        raise IndexStale()
    return LoadedIndex(index_id=index_id, target_word_id=row.word_id, word_ids=word_ids, sims=sims)


def rank_from_similarity(index: LoadedIndex, similarity: float) -> int:
    """rank = 1 + number of reference similarities strictly greater (ties share a rank).

    Compared in float32, exactly as the index stores it. Only the target has rank 1, so any
    other word is clamped to 2.
    """
    value = np.float32(similarity)
    position = int(np.searchsorted(index.neg_sims, -value, side="left"))
    return max(2, position + 1)


def proximity(rank: int, ref_count: int) -> float:
    """1 - ln(rank)/ln(ref_count), clamped to [0, 1]."""
    if rank <= 1:
        return 1.0
    if ref_count <= 1:
        return 0.0
    return min(1.0, max(0.0, 1.0 - math.log(rank) / math.log(ref_count)))


def rank_guess(target_word_id: int, guess_word_id: int) -> GuessRank:
    """Rank of a guess whose vector already exists (see words.services.get_or_embed_word).

    Costs two queries once the index is cached: index metadata and the similarity.
    """
    index = get_loaded_index(target_word_id)
    if guess_word_id == target_word_id:
        return GuessRank(rank=1, similarity=1.0, proximity=1.0)
    similarity = similarity_to_target(target_word_id, guess_word_id)
    rank = rank_from_similarity(index, similarity)
    return GuessRank(rank=rank, similarity=similarity, proximity=proximity(rank, index.ref_count))


def neighbor_word_ids(index: LoadedIndex, n: int) -> list[int]:
    """Ids of the n words closest to the target, best first, target excluded."""
    ids = [int(word_id) for word_id in index.word_ids[: n + 1]]
    return [word_id for word_id in ids if word_id != index.target_word_id][:n]


def neighbor_words(index: LoadedIndex, n: int) -> list[str]:
    ids = neighbor_word_ids(index, n)
    texts = dict(Word.objects.filter(pk__in=ids).values_list("pk", "text"))
    return [texts[word_id] for word_id in ids]


def index_ref_count(word_id: int) -> int:
    """Entries in the target's index (the dictionary size), or 0 when it has none yet."""
    count = TargetIndex.objects.filter(word_id=word_id).values_list("ref_count", flat=True).first()
    return count or 0


def neighbors_or_empty(word_id: int, count: int) -> list[str]:
    """The nearest words of a target, or [] when its index is unusable (the caller still
    has an answer to show)."""
    try:
        return neighbor_words(get_loaded_index(word_id), count)
    except IndexStale:
        return []
