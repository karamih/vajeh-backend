import pytest
from django.test import Client

from apps.accounts.tests.factories import UserFactory
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post

pytestmark = pytest.mark.django_db

LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/players/me/"


def test_logout_ends_the_session(client):
    client.force_login(UserFactory())
    assert client.get(ME).status_code == 200
    response = json_post(client, LOGOUT)
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(ME).status_code == 401  # no session, and no guest cookie either


def test_logout_without_a_session_is_a_no_op(client):
    assert json_post(client, LOGOUT).status_code == 204


def test_logout_leaves_a_guest_cookie_working(client):
    attach_guest(client, PlayerFactory())
    assert json_post(client, LOGOUT).status_code == 204
    assert client.get(ME).status_code == 200


def test_logout_needs_the_csrf_token():
    client = Client(enforce_csrf_checks=True)
    client.force_login(UserFactory())
    client.get("/api/v1/auth/csrf/")
    token = client.cookies["csrftoken"].value

    refused = json_post(client, LOGOUT)
    assert refused.status_code == 403
    assert client.get(ME).status_code == 200  # still signed in

    accepted = json_post(client, LOGOUT, headers={"X-CSRFToken": token})
    assert accepted.status_code == 204
    assert client.get(ME).status_code == 401
