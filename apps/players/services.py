import uuid
from datetime import timedelta

from django.db import IntegrityError, transaction

from apps.core.utils import now, utc_today
from apps.gamification.services import displayed_streak, xp_progress
from apps.players.models import Player
from apps.players.names import generate_identity

LAST_SEEN_INTERVAL = timedelta(minutes=5)
LOCALE_MAX = 20


def create_guest_player(
    *, platform: str = Player.Platform.WEB, locale: str = "", tz_offset_min: int | None = None
) -> Player:
    identity = generate_identity()
    return Player.objects.create(
        guest_token=uuid.uuid4(),
        display_name=identity.display_name,
        avatar_key=identity.avatar_key,
        first_platform=platform,
        locale=locale[:LOCALE_MAX],
        tz_offset_min=tz_offset_min,
    )


def get_or_create_user_player(user) -> Player:
    """The gameplay identity of a logged-in user (created on first use)."""
    player = Player.objects.select_related("user").filter(user_id=user.pk).first()
    if player is not None:
        return player
    identity = generate_identity()
    name = (user.name or "").strip()[:40] or identity.display_name
    try:
        with transaction.atomic():
            Player.objects.create(
                user_id=user.pk, display_name=name, avatar_key=identity.avatar_key
            )
    except IntegrityError:
        pass  # a concurrent request created it first
    return Player.objects.select_related("user").get(user_id=user.pk)


def bootstrap_player(
    current: Player | None,
    *,
    platform: str = Player.Platform.WEB,
    locale: str = "",
    tz_offset_min: int | None = None,
) -> Player:
    """Idempotent: create a guest when there is no identity, else refresh client info."""
    if current is None:
        return create_guest_player(platform=platform, locale=locale, tz_offset_min=tz_offset_min)
    changed: list[str] = []
    locale = locale[:LOCALE_MAX]
    if locale and locale != current.locale:
        current.locale = locale
        changed.append("locale")
    if tz_offset_min is not None and tz_offset_min != current.tz_offset_min:
        current.tz_offset_min = tz_offset_min
        changed.append("tz_offset_min")
    if changed:
        current.save(update_fields=[*changed, "updated_at"])
    return current


def update_profile(
    player: Player, *, display_name: str | None = None, avatar_key: str | None = None
) -> Player:
    changed: list[str] = []
    if display_name is not None and display_name != player.display_name:
        player.display_name = display_name
        changed.append("display_name")
    if avatar_key is not None and avatar_key != player.avatar_key:
        player.avatar_key = avatar_key
        changed.append("avatar_key")
    if changed:
        player.save(update_fields=[*changed, "updated_at"])
    return player


def touch_player(player: Player) -> None:
    """Record activity, at most one write per player every few minutes."""
    current = now()
    if current - player.last_seen_at >= LAST_SEEN_INTERVAL:
        Player.objects.filter(pk=player.pk).update(last_seen_at=current)
        player.last_seen_at = current


def player_data(player: Player) -> dict:
    """The Player object of 04-API-SPEC, ready for PlayerSerializer."""
    progress = xp_progress(player.xp)
    return {
        "id": player.pk,
        "is_guest": player.is_guest,
        "display_name": player.display_name,
        "avatar_key": player.avatar_key,
        "xp": player.xp,
        "level": progress.level,
        "xp_into_level": progress.xp_into_level,
        "xp_for_next_level": progress.xp_for_next_level,
        "streak": displayed_streak(player, utc_today()),
        "best_streak": player.best_streak,
        "total_stars": player.total_stars,
        "stages_completed": player.stages_completed,
        "plan": player.plan,
        "email": player.user.email if player.user_id else None,
    }
