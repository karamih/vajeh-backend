import pytest
from django.urls import reverse

from apps.puzzles.models import DailyChallenge, PipelineStatus, StageLevel
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.words.models import Word
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

DAILY_ADD = "admin:puzzles_dailychallenge_add"
STAGE_ADD = "admin:puzzles_stagelevel_add"
STAGE_LIST = "admin:puzzles_stagelevel_changelist"


def daily_data(**overrides):
    data = {"date": "2026-02-01", "word_text": "ocean", "notes": ""}
    data.update(overrides)
    return data


def stage_data(**overrides):
    data = {"number": "", "word_text": "ocean", "difficulty_tag": "easy", "notes": ""}
    data.update(overrides)
    return data


def form_errors(response):
    return response.context["adminform"].form.errors


def assert_saved(response):
    """Fail with Django's real form errors instead of a bare 200 != 302."""
    if response.status_code != 302:
        form = response.context["adminform"].form
        raise AssertionError(
            f"form not saved: errors={dict(form.errors)} non_field={form.non_field_errors()}"
        )


def pending_messages(client) -> list[str]:
    """Admin messages queued by the last save, read from the next page that renders them."""
    response = client.get(reverse(STAGE_LIST))
    return [str(message) for message in response.context["messages"]]


# --- daily ------------------------------------------------------------------------


def test_add_daily_creates_the_word_from_text(staff_client):
    response = staff_client.post(reverse(DAILY_ADD), daily_data(word_text="  Ocean "))
    assert_saved(response)
    daily = DailyChallenge.objects.get()
    assert daily.word.text == "ocean"
    assert daily.word.source == Word.Source.ADMIN
    assert daily.is_approved is False


def test_add_daily_reuses_an_existing_word(staff_client):
    existing = WordFactory(text="ocean", source=Word.Source.SEED_REFERENCE, is_reference=True)
    assert_saved(staff_client.post(reverse(DAILY_ADD), daily_data()))
    assert Word.objects.filter(text="ocean").count() == 1
    assert DailyChallenge.objects.get().word_id == existing.pk


@pytest.mark.parametrize("bad", ["two words", "ab1", "a", "x" * 31, "ocean!", "café", ""])
def test_invalid_word_text_is_rejected_inline(staff_client, bad):
    response = staff_client.post(reverse(DAILY_ADD), daily_data(word_text=bad))
    assert response.status_code == 200
    assert "word_text" in form_errors(response)
    assert not DailyChallenge.objects.exists()


def test_blocked_word_cannot_be_a_target(staff_client):
    WordFactory(text="rude", is_blocked=True)
    response = staff_client.post(reverse(DAILY_ADD), daily_data(word_text="rude"))
    assert response.status_code == 200
    assert "blocked" in str(form_errors(response)["word_text"])
    assert not DailyChallenge.objects.exists()


def test_duplicate_date_is_rejected_inline(staff_client):
    DailyChallengeFactory(date="2026-02-01")
    response = staff_client.post(reverse(DAILY_ADD), daily_data())
    assert response.status_code == 200
    assert "date" in form_errors(response)


def test_edit_form_shows_the_current_word(staff_client):
    daily = DailyChallengeFactory(word=WordFactory(text="ocean"))
    response = staff_client.get(reverse("admin:puzzles_dailychallenge_change", args=[daily.pk]))
    assert 'value="ocean"' in response.content.decode()


def test_edit_can_change_the_word(staff_client):
    daily = DailyChallengeFactory(word=WordFactory(text="ocean"))
    response = staff_client.post(
        reverse("admin:puzzles_dailychallenge_change", args=[daily.pk]),
        daily_data(date=str(daily.date), word_text="sea"),
    )
    assert_saved(response)
    daily.refresh_from_db()
    assert daily.word.text == "sea"


def test_pipeline_fields_cannot_be_posted(staff_client):
    response = staff_client.post(
        reverse(DAILY_ADD),
        daily_data(pipeline_status="ready", pipeline_error="hacked"),
    )
    assert_saved(response)
    daily = DailyChallenge.objects.get()
    assert daily.pipeline_status == PipelineStatus.PENDING
    assert daily.pipeline_error == ""


# --- stage ------------------------------------------------------------------------


def test_add_stage_without_number(staff_client):
    response = staff_client.post(reverse(STAGE_ADD), stage_data())
    assert_saved(response)
    stage = StageLevel.objects.get()
    assert stage.number is None
    assert stage.word.text == "ocean"
    assert stage.difficulty_tag == StageLevel.Difficulty.EASY


def test_stage_difficulty_is_required_and_validated(staff_client):
    for bad in ("", "expert"):
        response = staff_client.post(reverse(STAGE_ADD), stage_data(difficulty_tag=bad))
        assert response.status_code == 200
        assert "difficulty_tag" in form_errors(response)
    assert not StageLevel.objects.exists()


def test_stage_number_must_be_unique(staff_client):
    StageLevelFactory(number=1)
    response = staff_client.post(reverse(STAGE_ADD), stage_data(number="1"))
    assert response.status_code == 200
    assert "number" in form_errors(response)


def test_stage_number_gap_shows_a_warning(staff_client):
    assert_saved(staff_client.post(reverse(STAGE_ADD), stage_data(number="3")))
    assert any("not contiguous" in message for message in pending_messages(staff_client))
    assert StageLevel.objects.get().number == 3


def test_contiguous_numbers_show_no_warning(staff_client):
    assert_saved(staff_client.post(reverse(STAGE_ADD), stage_data(number="1")))
    assert not any("not contiguous" in message for message in pending_messages(staff_client))


def test_stage_list_shows_the_target_word(staff_client):
    StageLevelFactory(number=1, word=WordFactory(text="ocean"))
    response = staff_client.get(reverse(STAGE_LIST))
    assert "ocean" in response.content.decode()
