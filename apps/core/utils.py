import hashlib
from datetime import UTC, datetime

from django.conf import settings
from django.utils import timezone
from rest_framework.throttling import BaseThrottle


def now() -> datetime:
    """Timezone-aware current time (UTC)."""
    return timezone.now()


def hash_ip(ip: str) -> str:
    """Salted SHA-256 hex digest (64 chars). Raw IPs are never stored."""
    return hashlib.sha256(f"{settings.IP_HASH_SALT}:{ip}".encode()).hexdigest()


def truncate_user_agent(user_agent: str | None, max_length: int = 200) -> str:
    return (user_agent or "")[:max_length]


def describe_exception(exc: BaseException, limit: int = 2000) -> str:
    """One-line description for stored error fields: type, message and the direct cause."""
    text = f"{type(exc).__name__}: {exc}"
    cause = exc.__cause__
    if cause is not None:
        text += f" (caused by {type(cause).__name__}: {cause})"
    return text[:limit]


def utc_today():
    """Today's date in UTC (the game day for everybody)."""
    return now().astimezone(UTC).date()


def client_ip(request) -> str:
    """Client IP, honouring REST_FRAMEWORK['NUM_PROXIES'] (so it is the real client behind nginx)."""
    return BaseThrottle().get_ident(request) or ""
