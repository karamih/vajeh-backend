from django.conf import settings


def test_settings_loaded():
    assert settings.ROOT_URLCONF == "config.urls"
    assert settings.TIME_ZONE == "UTC"
    assert settings.USE_TZ is True
