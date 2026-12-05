import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.words.tests.factories import WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db


def test_search_matches_substrings(staff_client):
    WordFactory(text="ocean")
    WordFactory(text="mountain")
    response = staff_client.get(reverse("admin:words_word_changelist"), {"q": "cea"})
    assert [word.text for word in response.context["cl"].result_list] == ["ocean"]


def test_filter_by_blocked(staff_client):
    WordFactory(text="clean")
    WordFactory(text="rude", is_blocked=True)
    response = staff_client.get(reverse("admin:words_word_changelist"), {"is_blocked__exact": "1"})
    assert [word.text for word in response.context["cl"].result_list] == ["rude"]


def test_text_is_read_only_when_editing(staff_client):
    word = WordFactory(text="ocean")
    response = staff_client.get(reverse("admin:words_word_change", args=[word.pk]))
    assert response.status_code == 200
    assert 'name="text"' not in response.content.decode()


def test_add_form_has_a_text_input(staff_client):
    response = staff_client.get(reverse("admin:words_word_add"))
    assert 'name="text"' in response.content.decode()


def test_embedding_list_never_loads_vectors(staff_client):
    WordEmbeddingFactory()
    with CaptureQueriesContext(connection) as context:
        response = staff_client.get(reverse("admin:words_wordembedding_changelist"))
    assert response.status_code == 200
    assert all('"vector"' not in query["sql"] for query in context.captured_queries)


def test_embedding_detail_is_read_only_with_a_preview(staff_client, settings):
    embedding = WordEmbeddingFactory()
    url = reverse("admin:words_wordembedding_change", args=[embedding.pk])
    response = staff_client.get(url)
    assert response.status_code == 200
    assert f"{settings.EMBEDDING_DIM} dims" in response.content.decode()
    assert staff_client.post(url, {}).status_code == 403


def test_dictionary_versions_cannot_be_added_by_hand(staff_client):
    response = staff_client.get(reverse("admin:words_dictionaryversion_add"))
    assert response.status_code == 403
