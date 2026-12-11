import pytest
from django.test import Client

from apps.analytics.events import CLIENT_EVENT_NAMES
from apps.analytics.models import AnalyticsEvent
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db

URL = "/api/v1/analytics/events/"


@pytest.fixture
def guest(client):
    player = PlayerFactory(first_platform="pwa")
    attach_guest(client, player)
    return player


def send(client, events):
    return json_post(client, URL, {"events": events})


def error_of(response):
    return response.json()["error"]


def test_requires_an_identity():
    response = send(Client(), [{"name": "share_click"}])
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


def test_events_are_stored_for_the_player(client, guest):
    response = send(
        client,
        [
            {"name": "share_click", "props": {"mode": "stage", "stage": 4}},
            {"name": "pwa_installed"},
        ],
    )
    assert response.status_code == 204
    assert response.content == b""
    rows = list(AnalyticsEvent.objects.order_by("id"))
    assert [(row.name, row.props, row.player, row.platform) for row in rows] == [
        ("share_click", {"mode": "stage", "stage": 4}, guest, "pwa"),
        ("pwa_installed", {}, guest, "pwa"),
    ]


def test_the_client_timestamp_is_accepted_but_ignored(client, guest):
    send(client, [{"name": "session_start", "ts": "2001-01-01T00:00:00Z"}])
    assert AnalyticsEvent.objects.get().created_at.year >= 2026


@pytest.mark.parametrize("name", CLIENT_EVENT_NAMES)
def test_every_client_event_name_is_accepted(client, guest, name):
    assert send(client, [{"name": name}]).status_code == 204


@pytest.mark.parametrize(
    "name", ["signup", "login", "level_up", "badge_earned", "hint_used", "give_up", "nonsense", ""]
)
def test_server_only_and_unknown_names_are_rejected(client, guest, name):
    response = send(client, [{"name": "share_click"}, {"name": name}])
    assert response.status_code == 400
    assert error_of(response)["code"] == "validation_error"
    assert "events" in error_of(response)["details"]
    assert not AnalyticsEvent.objects.exists()  # the whole batch is refused


def test_a_batch_may_hold_twenty_events_but_not_twenty_one(client, guest):
    assert send(client, [{"name": "share_click"}] * 20).status_code == 204
    assert AnalyticsEvent.objects.count() == 20
    assert send(client, [{"name": "share_click"}] * 21).status_code == 400
    assert AnalyticsEvent.objects.count() == 20


@pytest.mark.parametrize("payload", [{}, {"events": []}, {"events": "x"}, {"events": [1]}])
def test_malformed_batches_are_rejected(client, guest, payload):
    response = json_post(client, URL, payload)
    assert response.status_code == 400
    assert not AnalyticsEvent.objects.exists()


def test_props_must_be_a_small_object(client, guest):
    assert send(client, [{"name": "share_click", "props": ["a"]}]).status_code == 400
    assert send(client, [{"name": "share_click", "props": "text"}]).status_code == 400
    big = {"blob": "x" * 3000}
    assert send(client, [{"name": "share_click", "props": big}]).status_code == 400
    assert not AnalyticsEvent.objects.exists()


def test_a_bad_timestamp_is_rejected(client, guest):
    assert send(client, [{"name": "share_click", "ts": "yesterday"}]).status_code == 400


def test_writes_need_the_csrf_token():
    client = Client(enforce_csrf_checks=True)
    attach_guest(client, PlayerFactory())
    assert send(client, [{"name": "share_click"}]).status_code == 403
