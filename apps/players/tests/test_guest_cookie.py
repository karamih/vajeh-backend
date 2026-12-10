import uuid

from django.core import signing
from django.http import HttpResponse

from apps.players.guest_cookie import SALT, read_guest_token, set_guest_cookie, sign_guest_token


def request_with(rf, settings, value):
    request = rf.get("/")
    request.COOKIES[settings.GUEST_COOKIE_NAME] = value
    return request


def test_cookie_flags_and_roundtrip(rf, settings):
    token = uuid.uuid4()
    response = HttpResponse()
    set_guest_cookie(response, token)
    cookie = response.cookies[settings.GUEST_COOKIE_NAME]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"
    assert cookie["path"] == "/"
    assert int(cookie["max-age"]) == settings.GUEST_COOKIE_MAX_AGE
    assert not cookie["secure"]
    assert read_guest_token(request_with(rf, settings, cookie.value)) == token


def test_secure_flag_follows_the_setting(settings):
    settings.GUEST_COOKIE_SECURE = True
    response = HttpResponse()
    set_guest_cookie(response, uuid.uuid4())
    assert response.cookies[settings.GUEST_COOKIE_NAME]["secure"]


def test_missing_cookie(rf):
    assert read_guest_token(rf.get("/")) is None


def test_tampered_cookie(rf, settings):
    value = sign_guest_token(uuid.uuid4())
    assert read_guest_token(request_with(rf, settings, value + "x")) is None
    assert read_guest_token(request_with(rf, settings, "garbage")) is None


def test_cookie_signed_with_another_salt_is_rejected(rf, settings):
    forged = signing.get_cookie_signer(salt="other-salt").sign(str(uuid.uuid4()))
    assert read_guest_token(request_with(rf, settings, forged)) is None


def test_validly_signed_but_malformed_token(rf, settings):
    assert read_guest_token(request_with(rf, settings, sign_guest_token("not-a-uuid"))) is None


def test_expired_cookie(rf, settings):
    value = sign_guest_token(uuid.uuid4())
    settings.GUEST_COOKIE_MAX_AGE = -1  # everything is already too old
    assert read_guest_token(request_with(rf, settings, value)) is None


def test_the_salt_is_versioned():
    assert SALT.endswith(".v1")
