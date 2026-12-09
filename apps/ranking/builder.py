import time

import numpy as np
from django.conf import settings
from django.utils import timezone

from apps.embeddings.service import embed_words
from apps.ranking.exceptions import IndexBuildError
from apps.ranking.models import TargetIndex
from apps.ranking.similarity import reference_similarities
from apps.words.models import DictionaryVersion, Word

INT32_MAX = np.iinfo(np.int32).max


def build_target_index(word: Word, *, context: str = "admin_save") -> TargetIndex:
    """Build (or rebuild) the TargetIndex of one target word (02-ARCHITECTURE section 4).

    1. make sure the target has a vector (embedded once, then cached)
    2. one SQL query: similarity of the target to every reference word, best first
    3. the target is always entry 0 with similarity 1.0 (inserted if it is not a reference word)
    4. pack ids as int32 LE and similarities as float32 LE, upsert the row
    """
    started = time.perf_counter()
    version = DictionaryVersion.objects.filter(is_active=True).first()
    if version is None:
        raise IndexBuildError("no active dictionary: import and activate one first")

    embed_words([word], context)  # raises on a model mismatch or provider failure
    rows = reference_similarities(word.pk)
    if not rows:
        raise IndexBuildError("no reference words with vectors under the active model")

    ids = np.fromiter((row[0] for row in rows), dtype=np.int64, count=len(rows))
    sims = np.fromiter((row[1] for row in rows), dtype=np.float32, count=len(rows))
    if not np.all(np.isfinite(sims)):
        raise IndexBuildError("similarity query returned non-finite values")
    if int(ids.max()) > INT32_MAX or word.pk > INT32_MAX:
        raise IndexBuildError("word id does not fit in int32")

    others = ids != word.pk
    packed_ids = np.concatenate(([word.pk], ids[others])).astype("<i4")
    packed_sims = np.concatenate(([1.0], sims[others])).astype("<f4")

    index, _ = TargetIndex.objects.update_or_create(
        word=word,
        defaults={
            "dictionary_version": version,
            "model_key": settings.EMBEDDING_MODEL_KEY,
            "ref_count": len(packed_ids),
            "word_ids": packed_ids.tobytes(),
            "sims": packed_sims.tobytes(),
            "built_at": timezone.now(),
            "build_ms": int((time.perf_counter() - started) * 1000),
        },
    )
    return index
