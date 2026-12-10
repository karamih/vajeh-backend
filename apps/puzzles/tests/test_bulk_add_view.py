import pytest
from django.contrib import messages
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.puzzles.models import StageLevel
from apps.ranking.tests.helpers import make_reference_set
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

BULK = "admin:puzzles_stagelevel_bulk_add"
LIST = "admin:puzzles_stagelevel_changelist"


@pytest.fixture
def ref():
    return make_reference_set(30)


def submit(client, words, **overrides):
    data = {"words": words, "difficulty": "easy", "approve": "on"}
    data.update(overrides)
    data = {key: value for key, value in data.items() if value is not None}
    return client.post(reverse(BULK), data)


def messages_of(response):
    return [(message.level, str(message)) for message in response.context["messages"]]


def test_page_loads_with_the_form(staff_client):
    response = staff_client.get(reverse(BULK))
    assert response.status_code == 200
    content = response.content.decode()
    for name in ("words", "difficulty", "approve"):
        assert f'name="{name}"' in content


def test_the_stage_list_links_to_the_page(staff_client):
    assert reverse(BULK) in staff_client.get(reverse(LIST)).content.decode()


def test_submitting_creates_approved_stages_and_shows_the_report(staff_client, ref):
    response = submit(staff_client, "zebra\napple")
    assert response.status_code == 200
    assert response.context["report"].created == [("zebra", 1), ("apple", 2)]
    assert StageLevel.objects.filter(is_approved=True).count() == 2
    assert (messages.SUCCESS, "Bulk add: 2 created (2 approved).") in messages_of(response)
    assert response.context["form"].initial["words"] == ""
    assert "stage 1" in response.content.decode()


def test_without_the_checkbox_stages_stay_unapproved(staff_client, ref):
    response = submit(staff_client, "zebra", approve=None)
    assert response.context["report"].created == [("zebra", None)]
    assert (messages.SUCCESS, "Bulk add: 1 created.") in messages_of(response)
    assert not StageLevel.objects.filter(is_approved=True).exists()


def test_failed_words_are_put_back_for_a_retry(staff_client, ref):
    WordFactory(text="rude", is_blocked=True)
    response = submit(staff_client, "zebra\nbad word\nrude")
    assert response.context["form"].initial["words"] == "bad word\nrude"
    assert response.context["form"].initial["approve"] is True
    levels = [level for level, _ in messages_of(response)]
    assert messages.WARNING in levels


def test_more_words_than_the_limit_are_rejected(staff_client, ref, settings):
    settings.ADMIN_BULK_LIMIT = 3
    response = submit(staff_client, "aa\nbb\ncc\ndd")
    assert response.status_code == 200
    assert "words" in response.context["form"].errors
    assert not StageLevel.objects.exists()


@pytest.mark.parametrize("text", ["", "# only comments\n\n"])
def test_a_list_without_words_is_rejected(staff_client, text):
    response = submit(staff_client, text)
    assert response.status_code == 200
    assert "words" in response.context["form"].errors


def test_an_unknown_difficulty_is_rejected(staff_client, ref):
    response = submit(staff_client, "zebra", difficulty="expert")
    assert "difficulty" in response.context["form"].errors
    assert not StageLevel.objects.exists()


def test_the_page_requires_a_login(client):
    response = client.get(reverse(BULK))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_staff_without_add_permission_get_403(client):
    client.force_login(UserFactory(is_staff=True))
    assert client.get(reverse(BULK)).status_code == 403
    assert submit(client, "zebra").status_code == 403
    assert not StageLevel.objects.exists()
