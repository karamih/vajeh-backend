from django.conf import settings
from django.test import Client

from apps.players.guest_cookie import sign_guest_token


def attach_guest(client: Client, player) -> Client:
    """Give a test client the signed guest cookie of `player`."""
    client.cookies[settings.GUEST_COOKIE_NAME] = sign_guest_token(player.guest_token)
    return client


def json_post(client: Client, url: str, data=None, **extra):
    return client.post(url, data=data, content_type="application/json", **extra)


def json_patch(client: Client, url: str, data=None, **extra):
    return client.patch(url, data=data, content_type="application/json", **extra)
