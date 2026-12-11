import pytest

from apps.core.services import database_ok, enabled_oauth_provider_ids, get_active_dictionary

pytestmark = pytest.mark.django_db


def test_database_ok():
    assert database_ok() is True


def test_no_active_dictionary_yet():
    assert get_active_dictionary() is None


def test_oauth_providers_follow_the_configured_credentials():
    assert enabled_oauth_provider_ids() == ["google", "microsoft"]  # config.settings.test
