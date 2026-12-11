from types import SimpleNamespace

import pytest
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.providers.base import AuthError
from django.contrib.auth import get_user_model

from apps.accounts.adapters import AccountAdapter, SocialAccountAdapter
from apps.accounts.oauth import SESSION_NEXT_KEY, callback_url
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
User = get_user_model()


class FakeLogin:
    """The few attributes of allauth's SocialLogin that the adapter reads."""

    def __init__(
        self, provider="google", email="ada@example.com", verified=True, user=None, avatar=None
    ):
        self.account = SimpleNamespace(provider=provider, get_avatar_url=lambda: avatar)
        self.user = user if user is not None else User()
        self.email_addresses = (
            [SimpleNamespace(email=email, verified=verified, primary=True)] if email else []
        )
        self.connected_to = None

    @property
    def is_existing(self):
        return bool(self.user.pk)

    def connect(self, request, user):
        self.connected_to = user


@pytest.fixture
def request_with_session(rf):
    def make(next_value=None):
        request = rf.get("/")
        request.session = {} if next_value is None else {SESSION_NEXT_KEY: next_value}
        return request

    return make


def refusal_location(raised):
    return raised.value.response["Location"]


# --- redirects --------------------------------------------------------------------


def test_login_redirect_returns_to_the_app_with_the_stored_next(request_with_session):
    url = AccountAdapter().get_login_redirect_url(request_with_session("/stages"))
    assert url == callback_url("ok", next_path="/stages")
    assert "status=ok" in url and "next=%2Fstages" in url


def test_login_redirect_defaults_when_nothing_was_stored(request_with_session):
    url = AccountAdapter().get_login_redirect_url(request_with_session())
    assert url == callback_url("ok")
    assert url.endswith("next=%2Fplay")


def test_login_redirect_ignores_a_tampered_next(request_with_session):
    url = AccountAdapter().get_login_redirect_url(request_with_session("//evil.com"))
    assert url.endswith("next=%2Fplay")


def test_signup_is_closed_for_accounts_but_open_for_social_login(rf):
    assert AccountAdapter().is_open_for_signup(rf.get("/")) is False
    adapter = SocialAccountAdapter()
    assert adapter.is_open_for_signup(rf.get("/"), FakeLogin()) is True
    assert adapter.is_auto_signup_allowed(rf.get("/"), FakeLogin()) is True


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthError.CANCELLED, "cancelled"),
        (None, "provider_error"),
        ("something-else", "provider_error"),
    ],
)
def test_authentication_errors_return_to_the_app(rf, error, reason):
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().on_authentication_error(
            rf.get("/"), "google", error=error, exception=RuntimeError("boom")
        )
    assert refusal_location(raised) == callback_url("error", reason=reason)


# --- pre_social_login -------------------------------------------------------------


def test_a_known_social_account_logs_in(rf):
    user = UserFactory(email="ada@example.com")
    login = FakeLogin(user=user)
    SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert login.connected_to is None


def test_a_disabled_user_is_refused_even_with_a_known_social_account(rf):
    user = UserFactory(is_active=False)
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().pre_social_login(rf.get("/"), FakeLogin(user=user))
    assert refusal_location(raised) == callback_url("error", reason="account_disabled")


def test_a_login_without_an_email_is_refused(rf):
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().pre_social_login(rf.get("/"), FakeLogin(email=None))
    assert refusal_location(raised) == callback_url("error", reason="email_required")


def test_a_new_email_becomes_a_new_account(rf):
    login = FakeLogin(email="new@example.com")
    SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert login.connected_to is None


@pytest.mark.parametrize("provider", ["google", "apple"])
def test_a_trusted_verified_email_is_linked_to_the_existing_user(rf, provider):
    owner = UserFactory(email="ada@example.com")
    login = FakeLogin(provider=provider, email="Ada@Example.COM", verified=True)
    SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert login.connected_to == owner


def test_a_trusted_but_unverified_email_is_refused(rf):
    UserFactory(email="ada@example.com")
    login = FakeLogin(provider="google", verified=False)
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert refusal_location(raised) == callback_url("error", reason="email_in_use")
    assert login.connected_to is None


def test_an_untrusted_provider_is_never_linked_even_when_verified(rf):
    UserFactory(email="ada@example.com")
    login = FakeLogin(provider="microsoft", verified=True)
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert refusal_location(raised) == callback_url("error", reason="email_in_use")
    assert login.connected_to is None


def test_the_owner_being_disabled_wins_over_linking(rf):
    UserFactory(email="ada@example.com", is_active=False)
    with pytest.raises(ImmediateHttpResponse) as raised:
        SocialAccountAdapter().pre_social_login(rf.get("/"), FakeLogin())
    assert refusal_location(raised) == callback_url("error", reason="account_disabled")


def test_the_primary_email_is_the_one_that_counts(rf):
    UserFactory(email="primary@example.com")
    login = FakeLogin(email="primary@example.com")
    login.email_addresses.insert(
        0, SimpleNamespace(email="other@example.com", verified=True, primary=False)
    )
    login.email_addresses.append(
        SimpleNamespace(email="x@example.com", verified=True, primary=False)
    )
    SocialAccountAdapter().pre_social_login(rf.get("/"), login)
    assert login.connected_to is not None


# --- populate_user ----------------------------------------------------------------


def populate(rf, login, data):
    return SocialAccountAdapter().populate_user(rf.get("/"), login, data)


def test_name_and_email_are_taken_from_the_provider_profile(rf):
    user = populate(
        rf, FakeLogin(), {"email": "Ada@Example.com", "first_name": "Ada", "last_name": "Lovelace"}
    )
    assert user.email.lower() == "ada@example.com"
    assert user.name == "Ada Lovelace"


def test_a_full_name_field_is_preferred(rf):
    assert populate(rf, FakeLogin(), {"email": "a@b.co", "name": "Ada King"}).name == "Ada King"


def test_missing_name_parts_are_fine(rf):
    user = populate(rf, FakeLogin(), {"email": "a@b.co", "first_name": None, "last_name": None})
    assert user.name == ""


def test_a_long_name_is_truncated(rf):
    assert len(populate(rf, FakeLogin(), {"email": "a@b.co", "first_name": "x" * 400}).name) == 150


def test_an_https_avatar_is_stored(rf):
    login = FakeLogin(avatar="https://img.example.com/a.png")
    assert populate(rf, login, {"email": "a@b.co"}).avatar_url == "https://img.example.com/a.png"


@pytest.mark.parametrize(
    "avatar", [None, "", "http://img.example.com/a.png", "https://x/" + "a" * 500]
)
def test_an_unusable_avatar_is_ignored(rf, avatar):
    assert populate(rf, FakeLogin(avatar=avatar), {"email": "a@b.co"}).avatar_url == ""


def test_an_avatar_lookup_failure_is_ignored(rf):
    login = FakeLogin()

    def boom():
        raise RuntimeError("provider app missing")

    login.account.get_avatar_url = boom
    assert populate(rf, login, {"email": "a@b.co"}).avatar_url == ""
