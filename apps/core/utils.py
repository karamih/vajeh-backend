import hashlib
from datetime import datetime

from django.conf import settings
from django.utils import timezone


def now() -> datetime:
    """Timezone-aware current time (UTC)."""
    return timezone.now()


def hash_ip(ip: str) -> str:
    """Salted SHA-256 hex digest (64 chars). Raw IPs are never stored."""
    return hashlib.sha256(f"{settings.IP_HASH_SALT}:{ip}".encode()).hexdigest()


def truncate_user_agent(user_agent: str | None, max_length: int = 200) -> str:
    return (user_agent or "")[:max_length]
