import uuid

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.tests.factories import UserFactory
from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory, UserPlayerFactory

pytestmark = pytest.mark.django_db


def test_defaults():
    player = PlayerFactory()
    assert isinstance(player.id, uuid.UUID)
    assert (player.xp, player.level) == (0, 1)
    assert (player.current_streak, player.best_streak) == (0, 0)
    assert player.plan == Player.Plan.FREE
    assert player.first_platform == Player.Platform.WEB
    assert player.last_seen_at is not None


def test_guest_vs_user_player():
    assert PlayerFactory().is_guest is True
    assert UserPlayerFactory().is_guest is False


def test_guest_token_is_unique():
    token = uuid.uuid4()
    PlayerFactory(guest_token=token)
    with pytest.raises(IntegrityError), transaction.atomic():
        PlayerFactory(guest_token=token)


def test_many_players_without_guest_token_allowed():
    UserPlayerFactory()
    UserPlayerFactory()


def test_one_player_per_user():
    user = UserFactory()
    UserPlayerFactory(user=user)
    with pytest.raises(IntegrityError), transaction.atomic():
        UserPlayerFactory(user=user)


def test_counters_cannot_be_negative():
    with pytest.raises(IntegrityError), transaction.atomic():
        PlayerFactory(xp=-1)


def test_merged_into_links_players():
    user_player = UserPlayerFactory()
    guest = PlayerFactory(merged_into=user_player, guest_token=None)
    assert list(user_player.merged_players.all()) == [guest]


def test_deleting_user_deletes_player():
    player = UserPlayerFactory()
    player.user.delete()
    assert not Player.objects.filter(pk=player.pk).exists()
