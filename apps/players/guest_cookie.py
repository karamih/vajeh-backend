import uuid

from django.conf import settings
from django.core import signing
from django.http import HttpRequest, HttpResponse

SALT = "vajeh.guest.v1"


def sign_guest_token(token: uuid.UUID | str) -> str:
    """The cookie value for a token (the same format set_signed_cookie produces)."""
    return signing.get_cookie_signer(salt=settings.GUEST_COOKIE_NAME + SALT).sign(str(token))


def set_guest_cookie(response: HttpResponse, token: uuid.UUID) -> None:
    response.set_signed_cookie(
        settings.GUEST_COOKIE_NAME,
        str(token),
        salt=SALT,
        max_age=settings.GUEST_COOKIE_MAX_AGE,
        path="/",
        secure=settings.GUEST_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def read_guest_token(request: HttpRequest) -> uuid.UUID | None:
    """The guest token from the signed cookie; None if missing, forged, expired or malformed."""
    raw = request.get_signed_cookie(
        settings.GUEST_COOKIE_NAME, default=None, salt=SALT, max_age=settings.GUEST_COOKIE_MAX_AGE
    )
    if raw is None:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None
