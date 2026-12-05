from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.game.models import GameSession
from apps.players.models import Player


class AnalyticsEvent(models.Model):
    # SET_NULL: events outlive a deleted player.
    player = models.ForeignKey(
        Player, null=True, blank=True, on_delete=models.SET_NULL, related_name="events"
    )
    name = models.CharField(max_length=50)
    props = models.JSONField(default=dict, blank=True)
    platform = models.CharField(
        max_length=10, choices=Player.Platform.choices, default=Player.Platform.WEB
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["name", "created_at"], name="event_name_created_idx")]

    def __str__(self) -> str:
        return self.name


class WordStats(TimeStampedModel):
    word = models.OneToOneField("words.Word", on_delete=models.CASCADE, related_name="stats")
    guess_count = models.PositiveIntegerField(default=0)
    unique_players = models.PositiveIntegerField(default=0)
    as_target_plays = models.PositiveIntegerField(default=0)
    as_target_wins = models.PositiveIntegerField(default=0)
    first_guessed_at = models.DateTimeField(null=True, blank=True)
    last_guessed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"stats:{self.word_id}"


class PuzzleStats(TimeStampedModel):
    mode = models.CharField(max_length=10, choices=GameSession.Mode.choices)
    daily = models.ForeignKey(
        "puzzles.DailyChallenge",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="stats",
    )
    stage = models.ForeignKey(
        "puzzles.StageLevel",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="stats",
    )
    plays = models.PositiveIntegerField(default=0)
    wins = models.PositiveIntegerField(default=0)
    give_ups = models.PositiveIntegerField(default=0)
    total_guesses = models.PositiveBigIntegerField(default=0)
    total_hints = models.PositiveBigIntegerField(default=0)
    total_duration_ms = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(mode="daily", daily__isnull=False, stage__isnull=True)
                    | Q(mode="stage", stage__isnull=False, daily__isnull=True)
                ),
                name="puzzlestats_mode_matches_puzzle",
            ),
            # NULLs are distinct in Postgres, so these only constrain rows that set the FK.
            models.UniqueConstraint(fields=["daily"], name="uniq_puzzlestats_daily"),
            models.UniqueConstraint(fields=["stage"], name="uniq_puzzlestats_stage"),
        ]

    def __str__(self) -> str:
        return f"stats:{self.mode}:{self.daily_id or self.stage_id}"
