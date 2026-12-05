import pytest
from django.db import IntegrityError, transaction

from apps.players.models import Badge, PlayerMergeLog
from apps.players.tests.factories import (
    BadgeFactory,
    PlayerBadgeFactory,
    PlayerFactory,
    UserPlayerFactory,
)

pytestmark = pytest.mark.django_db

SPEC_BADGE_CODES = [
    "first_win",
    "wins_10",
    "wins_50",
    "streak_3",
    "streak_7",
    "streak_30",
    "no_hint_win",
    "sniper",
    "stage_10",
    "stage_50",
    "stage_100",
    "daily_5",
]


def test_badges_are_seeded_in_spec_order():
    assert list(Badge.objects.values_list("code", flat=True)) == SPEC_BADGE_CODES


def test_seeded_badges_are_complete():
    for badge in Badge.objects.all():
        assert badge.name
        assert badge.description
        assert badge.icon_key


def test_badge_code_is_unique():
    with pytest.raises(IntegrityError), transaction.atomic():
        Badge.objects.create(code="first_win", name="Dup", description="x", icon_key="x")


def test_player_cannot_earn_the_same_badge_twice():
    player = PlayerFactory()
    badge = BadgeFactory()
    PlayerBadgeFactory(player=player, badge=badge)
    with pytest.raises(IntegrityError), transaction.atomic():
        PlayerBadgeFactory(player=player, badge=badge)


def test_deleting_player_deletes_their_badges():
    player_badge = PlayerBadgeFactory()
    player_badge.player.delete()
    assert not type(player_badge).objects.filter(pk=player_badge.pk).exists()


def test_merge_log_defaults():
    log = PlayerMergeLog.objects.create(
        guest_player=PlayerFactory(), user_player=UserPlayerFactory()
    )
    assert log.details == {}
    assert log.created_at is not None
