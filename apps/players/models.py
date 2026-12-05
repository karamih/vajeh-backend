import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class Player(TimeStampedModel):
    class Plan(models.TextChoices):
        FREE = "free", "Free"
        PREMIUM = "premium", "Premium"

    class Platform(models.TextChoices):
        WEB = "web", "Web"
        PWA = "pwa", "PWA"
        TWA = "twa", "TWA"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="player",
    )
    guest_token = models.UUIDField(unique=True, null=True, blank=True)
    # A generated name ("Curious Fox 482") is assigned by the bootstrap service in Phase 05.
    display_name = models.CharField(max_length=40, default="Player")
    avatar_key = models.CharField(max_length=30, default="fox")

    xp = models.PositiveIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=1)
    current_streak = models.PositiveIntegerField(default=0)
    best_streak = models.PositiveIntegerField(default=0)
    last_daily_win_date = models.DateField(null=True, blank=True)

    total_wins = models.PositiveIntegerField(default=0)
    total_guesses = models.PositiveIntegerField(default=0)
    total_hints = models.PositiveIntegerField(default=0)
    total_play_ms = models.PositiveBigIntegerField(default=0)
    stages_completed = models.PositiveIntegerField(default=0)
    total_stars = models.PositiveIntegerField(default=0)

    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.FREE)
    premium_until = models.DateTimeField(null=True, blank=True)
    first_platform = models.CharField(max_length=10, choices=Platform.choices, default=Platform.WEB)
    locale = models.CharField(max_length=20, blank=True)
    country_code = models.CharField(max_length=2, blank=True)
    tz_offset_min = models.SmallIntegerField(null=True, blank=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    merged_into = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="merged_players",
    )

    @property
    def is_guest(self) -> bool:
        return self.user_id is None

    def __str__(self) -> str:
        return self.display_name


class PlayerMergeLog(models.Model):
    guest_player = models.ForeignKey(
        Player, on_delete=models.PROTECT, related_name="merge_logs_as_guest"
    )
    user_player = models.ForeignKey(
        Player, on_delete=models.PROTECT, related_name="merge_logs_as_user"
    )
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"merge {self.guest_player_id} -> {self.user_player_id}"


class Badge(TimeStampedModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    icon_key = models.CharField(max_length=40)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "code"]

    def __str__(self) -> str:
        return self.code


class PlayerBadge(models.Model):
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="player_badges")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="player_badges")
    earned_at = models.DateTimeField(default=timezone.now)
    session = models.ForeignKey(
        "game.GameSession",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="awarded_badges",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["player", "badge"], name="uniq_player_badge"),
        ]

    def __str__(self) -> str:
        return f"{self.player_id}:{self.badge_id}"
