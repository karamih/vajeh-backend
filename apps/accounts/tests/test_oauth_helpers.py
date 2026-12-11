import pytest

from apps.accounts.oauth import (
    DEFAULT_NEXT,
    callback_url,
    provider_display_name,
    provider_start_path,
    read_next,
    sanitize_next,
)


@pytest.mark.parametrize("raw", ["/stages", "/stages/4", "/play?tab=daily", "/a/b/c", " /stages "])
def test_safe_paths_are_kept(raw):
    assert sanitize_next(raw) == raw.strip()


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        "stages",
        "//evil.com",
        "///evil.com",
        "/\\evil.com",
        "\\\\evil.com",
        "https://evil.com",
        "http://evil.com/x",
        "javascript:alert(1)",
        "/ok\nnot",
        "/ok\x00",
        "/" + "a" * 200,
    ],
)
def test_unsafe_values_fall_back_to_the_default(raw):
    assert sanitize_next(raw) == DEFAULT_NEXT


def test_ok_callback_url(settings):
    settings.SITE_URL = "https://vajeh.lol/"
    assert (
        callback_url("ok", next_path="/stages")
        == "https://vajeh.lol/auth/callback?status=ok&next=%2Fstages"
    )


def test_ok_callback_never_carries_an_unsafe_next(settings):
    settings.SITE_URL = "https://vajeh.lol"
    assert callback_url("ok", next_path="//evil.com").endswith("&next=%2Fplay")
    assert callback_url("ok").endswith("&next=%2Fplay")


def test_error_callback_url(settings):
    settings.SITE_URL = "https://vajeh.lol"
    assert (
        callback_url("error", reason="email_in_use")
        == "https://vajeh.lol/auth/callback?status=error&reason=email_in_use"
    )
    assert callback_url("error") == "https://vajeh.lol/auth/callback?status=error"


def test_provider_names_and_paths():
    assert provider_display_name("microsoft") == "Microsoft"
    assert provider_display_name("github") == "Github"
    assert provider_start_path("google") == "/api/v1/auth/oauth/google/start/"


def test_read_next_handles_missing_and_tampered_sessions(rf):
    request = rf.get("/")
    assert read_next(request) == DEFAULT_NEXT  # no session at all
    request.session = {"vajeh_oauth_next": "//evil.com"}
    assert read_next(request) == DEFAULT_NEXT
    request.session = {"vajeh_oauth_next": "/stages"}
    assert read_next(request) == "/stages"
