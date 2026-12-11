import logging

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthError
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponseRedirect

from apps.accounts.oauth import (
    REASON_ACCOUNT_DISABLED,
    REASON_CANCELLED,
    REASON_EMAIL_IN_USE,
    REASON_EMAIL_REQUIRED,
    REASON_PROVIDER_ERROR,
    callback_url,
    read_next,
)

logger = logging.getLogger(__name__)
AVATAR_MAX_LENGTH = 500
NAME_MAX_LENGTH = 150


def _refuse(reason: str, *, provider: str = "") -> ImmediateHttpResponse:
    logger.warning("oauth login refused: %s (provider=%s)", reason, provider or "-")
    return ImmediateHttpResponse(HttpResponseRedirect(callback_url("error", reason=reason)))


def provider_email(sociallogin) -> str:
    """The email the provider reported (primary one first), lowercased; '' when there is none."""
    addresses = list(sociallogin.email_addresses)
    chosen = next((a for a in addresses if getattr(a, "primary", False)), None)
    if chosen is None and addresses:
        chosen = addresses[0]
    email = chosen.email if chosen is not None else (sociallogin.user.email or "")
    return (email or "").strip().lower()


def email_is_trusted(sociallogin, email: str) -> bool:
    """True when this provider is trusted AND it reports this exact email as verified."""
    if sociallogin.account.provider not in settings.OAUTH_TRUSTED_EMAIL_PROVIDERS:
        return False
    return any(
        getattr(a, "verified", False) and a.email.strip().lower() == email
        for a in sociallogin.email_addresses
    )


def _avatar_url(sociallogin) -> str:
    try:
        url = sociallogin.account.get_avatar_url() or ""
    except Exception:
        return ""
    return url if url.startswith("https://") and len(url) <= AVATAR_MAX_LENGTH else ""


class AccountAdapter(DefaultAccountAdapter):
    """Accounts are created only through social login: local signup is closed."""

    def is_open_for_signup(self, request):
        return False

    def get_login_redirect_url(self, request):
        return callback_url("ok", next_path=read_next(request))


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return True

    def is_auto_signup_allowed(self, request, sociallogin):
        return True  # the signup form is never shown: the provider profile is enough

    def on_authentication_error(
        self, request, provider, error=None, exception=None, extra_context=None
    ):
        """Never show allauth's error page: send the browser back to the app with a reason."""
        if exception is not None:
            logger.warning("oauth error from %s: %r", provider, exception)
        reason = REASON_CANCELLED if error == AuthError.CANCELLED else REASON_PROVIDER_ERROR
        raise _refuse(reason, provider=str(provider))

    def pre_social_login(self, request, sociallogin):
        """Decide what happens to a login before allauth processes it.

        - a known social account logs in (unless its user is disabled)
        - a login without an email cannot become an account
        - an email that already belongs to a user is linked only when a trusted provider
          reports it verified; otherwise the sign-in is refused (never a duplicate user)
        """
        provider = sociallogin.account.provider
        if sociallogin.is_existing:
            if not sociallogin.user.is_active:
                raise _refuse(REASON_ACCOUNT_DISABLED, provider=provider)
            return

        email = provider_email(sociallogin)
        if not email:
            raise _refuse(REASON_EMAIL_REQUIRED, provider=provider)
        owner = get_user_model().objects.filter(email__iexact=email).first()
        if owner is None:
            return  # a brand-new account
        if not owner.is_active:
            raise _refuse(REASON_ACCOUNT_DISABLED, provider=provider)
        if email_is_trusted(sociallogin, email):
            sociallogin.connect(request, owner)
            return
        raise _refuse(REASON_EMAIL_IN_USE, provider=provider)

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        parts = (data.get("first_name"), data.get("last_name"))
        name = (data.get("name") or " ".join(part for part in parts if part)).strip()
        user.name = name[:NAME_MAX_LENGTH]
        avatar = _avatar_url(sociallogin)
        if avatar:
            user.avatar_url = avatar
        return user
