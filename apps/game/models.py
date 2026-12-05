import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel
from apps.players.models import Player


class GameSession(TimeStampedModel):
    class Mode(models.TextChoices):
        DAILY = "daily", "Daily"
        STAGE = "stage", "Stage"

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        WON = "won", "Won"
        GAVE_UP = "gave_up", "Gave up"
        ABANDONED = "abandoned", "Abandoned"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="sessions")
    mode = models.CharField(max_length=10, choices=Mode.choices)
    daily = models.ForeignKey(
        "puzzles.DailyChallenge",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sessions",
    )
    stage = models.ForeignKey(
        "puzzles.StageLevel",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sessions",
    )
    # Denormalized target word (the puzzle's word at play time).
    word = models.ForeignKey("words.Word", on_delete=models.PROTECT, related_name="sessions")
    attempt_number = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    active_ms = models.PositiveIntegerField(null=True, blank=True)
    guess_count = models.PositiveIntegerField(default=0)
    invalid_count = models.PositiveIntegerField(default=0)
    hint_count = models.PositiveIntegerField(default=0)
    best_rank = models.PositiveIntegerField(null=True, blank=True)
    stars = models.PositiveSmallIntegerField(null=True, blank=True)
    xp_awarded = models.PositiveIntegerField(default=0)
    is_first_win = models.BooleanField(default=False)
    # Deliberately no default: the start-session service must set it explicitly.
    was_guest = models.BooleanField()
    platform = models.CharField(
        max_length=10, choices=Player.Platform.choices, default=Player.Platform.WEB
    )
    user_agent = models.CharField(max_length=200, blank=True)
    ip_hash = models.CharField(max_length=64, blank=True)
    locale = models.CharField(max_length=20, blank=True)
    tz_offset_min = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(mode="daily", daily__isnull=False, stage__isnull=True)
                    | Q(mode="stage", stage__isnull=False, daily__isnull=True)
                ),
                name="session_mode_matches_puzzle",
            ),
            models.CheckConstraint(
                condition=Q(attempt_number__gte=1), name="session_attempt_positive"
            ),
            models.CheckConstraint(
                condition=Q(stars__isnull=True) | Q(stars__range=(1, 3)),
                name="session_stars_range",
            ),
            models.UniqueConstraint(fields=["player", "daily"], name="uniq_session_player_daily"),
            models.UniqueConstraint(
                fields=["player", "stage", "attempt_number"],
                name="uniq_session_player_stage_attempt",
            ),
            models.UniqueConstraint(
                fields=["player", "stage"],
                condition=Q(status="in_progress"),
                name="uniq_session_one_active_per_stage",
            ),
        ]
        indexes = [
            models.Index(fields=["player", "status"], name="gs_player_status_idx"),
            models.Index(fields=["stage", "status"], name="gs_stage_status_idx"),
            models.Index(fields=["daily", "status"], name="gs_daily_status_idx"),
            models.Index(fields=["started_at"], name="gs_started_at_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.mode} session {self.id}"


class Guess(models.Model):
    class Source(models.TextChoices):
        GUESS = "guess", "Guess"
        HINT = "hint", "Hint"

    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="guesses")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="guesses")
    word = models.ForeignKey("words.Word", on_delete=models.PROTECT, related_name="guesses")
    # The service must truncate user input to 60 characters before saving.
    raw_text = models.CharField(max_length=60)
    index_in_session = models.PositiveIntegerField()
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.GUESS)
    rank = models.PositiveIntegerField()
    similarity = models.FloatField()  # internal only, never serialized
    proximity = models.FloatField()
    is_new_best = models.BooleanField(default=False)
    is_win = models.BooleanField(default=False)
    ms_since_start = models.PositiveIntegerField(default=0)
    ms_since_prev = models.PositiveIntegerField(default=0)
    embedding_cache_hit = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "word"], name="uniq_guess_session_word"),
            models.CheckConstraint(condition=Q(rank__gte=1), name="guess_rank_positive"),
            models.CheckConstraint(
                condition=Q(proximity__gte=0, proximity__lte=1), name="guess_proximity_range"
            ),
        ]
        indexes = [
            models.Index(fields=["session", "rank"], name="guess_session_rank_idx"),
            models.Index(fields=["player", "created_at"], name="guess_player_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.raw_text} #{self.rank}"


class InvalidGuess(models.Model):
    class Reason(models.TextChoices):
        INVALID_FORMAT = "invalid_format", "Invalid format"
        NOT_FOUND = "not_found", "Not found"
        BLOCKED = "blocked", "Blocked"

    session = models.ForeignKey(
        GameSession,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="invalid_guesses",
    )
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="invalid_guesses")
    # The service must truncate both fields to 60 characters before saving.
    raw_text = models.CharField(max_length=60)
    normalized = models.CharField(max_length=60, blank=True)
    reason = models.CharField(max_length=20, choices=Reason.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.raw_text} ({self.reason})"
