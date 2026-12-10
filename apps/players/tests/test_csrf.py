import pytest
from django.test import Client

from apps.players.models import Player
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_patch, json_post

pytestmark = pytest.mark.django_db

BOOTSTRAP = "/api/v1/players/bootstrap/"
ME = "/api/v1/players/me/"


def csrf_client() -> tuple[Client, dict]:
    client = Client(enforce_csrf_checks=True)
    client.get("/api/v1/auth/csrf/")
    return client, {"X-CSRFToken": client.cookies["csrftoken"].value}


def test_bootstrap_requires_a_csrf_token():
    client = Client(enforce_csrf_checks=True)  # no csrftoken cookie at all
    response = json_post(client, BOOTSTRAP)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert not Player.objects.exists()


def test_bootstrap_rejects_a_wrong_token():
    client, _ = csrf_client()
    response = json_post(client, BOOTSTRAP, headers={"X-CSRFToken": "wrong"})
    assert response.status_code == 403
    assert not Player.objects.exists()


def test_bootstrap_accepts_the_right_token():
    client, headers = csrf_client()
    assert json_post(client, BOOTSTRAP, headers=headers).status_code == 200
    assert Player.objects.count() == 1


def test_guest_writes_need_the_token():
    client, headers = csrf_client()
    player = PlayerFactory(display_name="Old Name")
    attach_guest(client, player)

    assert json_patch(client, ME, {"display_name": "Hacked"}).status_code == 403
    player.refresh_from_db()
    assert player.display_name == "Old Name"

    response = json_patch(client, ME, {"display_name": "New Name"}, headers=headers)
    assert response.status_code == 200
    player.refresh_from_db()
    assert player.display_name == "New Name"


def test_reads_never_need_the_token():
    client = Client(enforce_csrf_checks=True)
    attach_guest(client, PlayerFactory())
    assert client.get(ME).status_code == 200
