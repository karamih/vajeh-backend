import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.puzzles.tests.factories import StageLevelFactory
from apps.ranking.preview import ERROR_FORMAT
from apps.ranking.tests.helpers import make_reference_set

pytestmark = pytest.mark.django_db

MODELS = ["stagelevel", "dailychallenge"]


def url(model, kind):
    return reverse(f"admin:puzzles_{model}_{kind}")


@pytest.mark.parametrize("model", MODELS)
def test_the_endpoint_returns_the_nearest_words(staff_client, model):
    ref = make_reference_set(40)
    response = staff_client.get(url(model, "neighbors"), {"word": ref.words[0].text})
    assert response.status_code == 200
    body = response.json()
    assert body["error"] is None
    assert body["word"] == ref.words[0].text
    assert [item["rank"] for item in body["neighbors"]] == list(range(2, 32))
    assert body["neighbors"][0]["word"] == ref.words[1].text
    assert set(body["neighbors"][0]) == {"rank", "word", "similarity"}


@pytest.mark.parametrize("model", MODELS)
def test_a_missing_word_is_reported_in_the_payload(staff_client, model):
    body = staff_client.get(url(model, "neighbors")).json()
    assert body["error"] == ERROR_FORMAT
    assert body["neighbors"] == []


@pytest.mark.parametrize("model", MODELS)
def test_the_endpoint_requires_a_login(client, model):
    response = client.get(url(model, "neighbors"), {"word": "ocean"})
    assert response.status_code == 302
    assert "login" in response["Location"]


@pytest.mark.parametrize("model", MODELS)
def test_staff_without_view_permission_get_403(client, model):
    client.force_login(UserFactory(is_staff=True))
    assert client.get(url(model, "neighbors"), {"word": "ocean"}).status_code == 403


@pytest.mark.parametrize("model", MODELS)
def test_the_add_form_has_the_preview_panel(staff_client, model):
    content = staff_client.get(url(model, "add")).content.decode()
    assert 'id="neighbor-preview"' in content
    assert f'data-url="{url(model, "neighbors")}"' in content
    assert "puzzles/neighbor_preview.js" in content


def test_the_change_form_has_the_preview_panel(staff_client):
    stage = StageLevelFactory()
    change = reverse("admin:puzzles_stagelevel_change", args=[stage.pk])
    content = staff_client.get(change).content.decode()
    assert 'id="neighbor-preview"' in content
