import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from django.conf import settings

from apps.core.utils import describe_exception
from apps.ranking.builder import build_target_index
from apps.ranking.models import TargetIndex
from apps.words.models import Word

logger = logging.getLogger(__name__)

# (position, total, word, build_ms or None, error or None)
ProgressCallback = Callable[[int, int, Word, int | None, str | None], None]


@dataclass
class RebuildReport:
    built: list[tuple[Word, int]] = field(default_factory=list)  # (word, build_ms)
    failed: list[tuple[Word, str]] = field(default_factory=list)  # (word, error)


def find_stale_word_ids(word_ids: Iterable[int]) -> set[int]:
    """Words whose index is missing, belongs to an inactive dictionary or another model."""
    ids = set(word_ids)
    fresh = set(
        TargetIndex.objects.filter(
            word_id__in=ids,
            dictionary_version__is_active=True,
            model_key=settings.EMBEDDING_MODEL_KEY,
        ).values_list("word_id", flat=True)
    )
    return ids - fresh


def rebuild_target_indexes(
    words: Iterable[Word],
    *,
    context: str = "rebuild",
    on_progress: ProgressCallback | None = None,
) -> RebuildReport:
    """Build the index of every word. A failing word is reported and never stops the rest."""
    targets = list(words)
    report = RebuildReport()
    for position, word in enumerate(targets, start=1):
        build_ms: int | None = None
        error: str | None = None
        try:
            build_ms = build_target_index(word, context=context).build_ms
        except Exception as exc:
            logger.exception("rebuilding the index of %r failed", word.text)
            error = describe_exception(exc)
            report.failed.append((word, error))
        else:
            report.built.append((word, build_ms))
        if on_progress is not None:
            on_progress(position, len(targets), word, build_ms, error)
    return report
