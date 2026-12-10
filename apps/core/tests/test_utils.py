from datetime import UTC

from apps.core.utils import (
    client_ip,
    describe_exception,
    hash_ip,
    now,
    truncate_user_agent,
    utc_today,
)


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


def test_describe_exception_includes_the_cause():
    try:
        try:
            raise ValueError("inner")
        except ValueError as inner:
            raise RuntimeError("outer") from inner
    except RuntimeError as exc:
        assert describe_exception(exc) == "RuntimeError: outer (caused by ValueError: inner)"


def test_describe_exception_is_truncated():
    assert len(describe_exception(RuntimeError("x" * 5000))) == 2000


def test_utc_today_is_the_utc_date():
    assert utc_today() == now().astimezone(UTC).date()


def test_client_ip_uses_the_connecting_address_by_default(rf):
    request = rf.get("/", REMOTE_ADDR="198.51.100.9", HTTP_X_FORWARDED_FOR="1.2.3.4")
    assert client_ip(request) == "198.51.100.9"


def test_client_ip_behind_one_proxy_uses_the_address_the_proxy_saw(rf, settings):
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    request = rf.get("/", REMOTE_ADDR="10.0.0.2", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7")
    assert client_ip(request) == "203.0.113.7"  # an injected leading entry is ignored
