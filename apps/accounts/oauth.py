from urllib.parse import urlencode

from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme

PROVIDER_NAMES = {"google": "Google", "microsoft": "Microsoft", "apple": "Apple"}
SESSION_NEXT_KEY = "vajeh_oauth_next"
DEFAULT_NEXT = "/play"
NEXT_MAX_LENGTH = 200

# `reason` values of {SITE_URL}/auth/callback?status=error&reason=...
REASON_CANCELLED = "cancelled"
REASON_PROVIDER_ERROR = "provider_error"
REASON_EMAIL_REQUIRED = "email_required"
REASON_EMAIL_IN_USE = "email_in_use"
REASON_ACCOUNT_DISABLED = "account_disabled"


def enabled_provider_ids() -> list[str]:
    return list(settings.OAUTH_PROVIDERS)


def provider_display_name(provider_id: str) -> str:
    return PROVIDER_NAMES.get(provider_id, provider_id.capitalize())


def provider_start_path(provider_id: str) -> str:
    return f"/api/v1/auth/oauth/{provider_id}/start/"


def sanitize_next(raw: str | None) -> str:
    """A same-site relative path, or the default. Never an absolute or protocol-relative URL."""
    value = (raw or "").strip()
    if (
        not value
        or len(value) > NEXT_MAX_LENGTH
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or not url_has_allowed_host_and_scheme(value, allowed_hosts=set())
    ):
        return DEFAULT_NEXT
    return value


def callback_url(status: str, *, next_path: str | None = None, reason: str | None = None) -> str:
    """Where the browser lands after the OAuth round trip (04-API-SPEC "Auth")."""
    params = {"status": status}
    if status == "ok":
        params["next"] = sanitize_next(next_path)
    elif reason:
        params["reason"] = reason
    return f"{settings.SITE_URL.rstrip('/')}/auth/callback?{urlencode(params)}"


def read_next(request) -> str:
    """The `next` path the start view stored in the session (default when there is none)."""
    session = getattr(request, "session", None)
    if session is None:
        return DEFAULT_NEXT
    return sanitize_next(session.get(SESSION_NEXT_KEY))
