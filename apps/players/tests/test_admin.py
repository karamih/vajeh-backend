import pytest
from django.contrib import admin
from django.urls import reverse

from apps.players.models import Player
from apps.players.tests.factories import (
    BadgeFactory,
    PlayerBadgeFactory,
    PlayerFactory,
    UserPlayerFactory,
)

pytestmark = pytest.mark.django_db


def test_account_type_filter(staff_client):
    PlayerFactory(display_name="Guesty")
    UserPlayerFactory(display_name="Registered Rita")
    url = reverse("admin:players_player_changelist")

    guests = staff_client.get(url, {"account": "guest"}).context["cl"].result_list
    assert [player.display_name for player in guests] == ["Guesty"]

    registered = staff_client.get(url, {"account": "registered"}).context["cl"].result_list
    assert [player.display_name for player in registered] == ["Registered Rita"]


def test_players_cannot_be_added_by_hand(staff_client):
    assert staff_client.get(reverse("admin:players_player_add")).status_code == 403


def test_only_profile_and_plan_fields_are_editable():
    readonly = set(admin.site._registry[Player].readonly_fields)
    assert {"xp", "level", "current_streak", "total_wins", "stages_completed"} <= readonly
    assert not readonly & {"display_name", "avatar_key", "plan", "premium_until"}


def test_player_page_lists_earned_badges(staff_client):
    player = PlayerFactory()
    badge = BadgeFactory(code="shiny_test_badge", name="Shiny Test Badge")
    PlayerBadgeFactory(player=player, badge=badge)
    response = staff_client.get(reverse("admin:players_player_change", args=[player.pk]))
    assert response.status_code == 200
    assert "shiny_test_badge" in response.content.decode()
