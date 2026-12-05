from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class TargetIndex(TimeStampedModel):
    """Per-target precomputed similarities (02-ARCHITECTURE §4).

    word_ids: int32 little-endian bytes, sorted by similarity DESC.
    sims: float32 little-endian bytes, same order. Always defer these in lists.
    """

    word = models.OneToOneField("words.Word", on_delete=models.CASCADE, related_name="target_index")
    dictionary_version = models.ForeignKey(
        "words.DictionaryVersion", on_delete=models.PROTECT, related_name="target_indexes"
    )
    model_key = models.CharField(max_length=40)
    ref_count = models.PositiveIntegerField()
    word_ids = models.BinaryField()
    sims = models.BinaryField()
    built_at = models.DateTimeField(default=timezone.now)
    build_ms = models.PositiveIntegerField(default=0)

    @property
    def is_stale(self) -> bool:
        return not self.dictionary_version.is_active

    def __str__(self) -> str:
        return f"TargetIndex({self.word_id})"
