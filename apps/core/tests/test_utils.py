from datetime import UTC

from apps.core.utils import hash_ip, now, truncate_user_agent


def test_hash_ip_is_deterministic_64_hex(settings):
    settings.IP_HASH_SALT = "salt-a"
    first = hash_ip("203.0.113.9")
    assert first == hash_ip("203.0.113.9")
    assert len(first) == 64
    int(first, 16)


def test_hash_ip_depends_on_salt_and_ip(settings):
    settings.IP_HASH_SALT = "salt-a"
    a = hash_ip("203.0.113.9")
    assert a != hash_ip("203.0.113.10")
    settings.IP_HASH_SALT = "salt-b"
    assert a != hash_ip("203.0.113.9")


def test_truncate_user_agent():
    assert truncate_user_agent("x" * 500) == "x" * 200
    assert truncate_user_agent(None) == ""
    assert truncate_user_agent("abc", max_length=2) == "ab"


def test_now_is_timezone_aware_utc():
    value = now()
    assert value.tzinfo is not None
    assert value.utcoffset().total_seconds() == 0
    assert value.astimezone(UTC).tzinfo == UTC
