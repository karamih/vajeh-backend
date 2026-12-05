import pytest

from apps.core.services import get_active_dictionary
from apps.words.tests.factories import DictionaryVersionFactory

pytestmark = pytest.mark.django_db


def test_get_active_dictionary_returns_the_active_one():
    DictionaryVersionFactory(name="old", is_active=False)
    active = DictionaryVersionFactory(name="v1", is_active=True)
    assert get_active_dictionary() == active


def test_health_and_config_report_active_dictionary(client):
    DictionaryVersionFactory(name="v1", is_active=True, ref_word_count=50000)
    assert client.get("/api/v1/health/").json()["dictionary"] == "v1"
    assert client.get("/api/v1/config/").json()["ref_word_count"] == 50000
