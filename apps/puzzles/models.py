from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class PipelineStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


class PuzzleBase(TimeStampedModel):
    """Fields shared by DailyChallenge and StageLevel."""

    word = models.ForeignKey("words.Word", on_delete=models.PROTECT, related_name="%(class)s_set")
    is_approved = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    pipeline_status = models.CharField(
        max_length=10, choices=PipelineStatus.choices, default=PipelineStatus.PENDING
    )
    pipeline_error = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        abstract = True


class DailyChallenge(PuzzleBase):
    date = models.DateField(unique=True)

    class Meta:
        ordering = ["-date"]

    @property
    def number(self) -> int:
        return (self.date - settings.DAILY_EPOCH_DATE).days + 1

    def __str__(self) -> str:
        return f"Daily {self.date}"


class StageLevel(PuzzleBase):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    # Assigned by the activation pipeline on approval (Phase 04); NULLs may repeat.
    number = models.PositiveIntegerField(null=True, blank=True, unique=True)
    difficulty_tag = models.CharField(
        max_length=6, choices=Difficulty.choices, default=Difficulty.EASY
    )

    class Meta:
        ordering = ["number"]
        constraints = [
            models.CheckConstraint(
                condition=Q(number__isnull=True) | Q(number__gte=1),
                name="stage_number_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"Stage {self.number}" if self.number else "Stage (unnumbered)"
