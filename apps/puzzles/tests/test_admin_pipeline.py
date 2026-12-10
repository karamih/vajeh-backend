import pytest
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.urls import reverse

from apps.puzzles.models import DailyChallenge, PipelineStatus, StageLevel
from apps.puzzles.services import activate_puzzle
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

STAGE_ADD = "admin:puzzles_stagelevel_add"
STAGE_LIST = "admin:puzzles_stagelevel_changelist"
DAILY_ADD = "admin:puzzles_dailychallenge_add"
DAILY_LIST = "admin:puzzles_dailychallenge_changelist"


@pytest.fixture
def ref():
    return make_reference_set(30)


def stage_form(word_text, **overrides):
    data = {"number": "", "word_text": word_text, "difficulty_tag": "easy", "notes": ""}
    data.update(overrides)
    return data


def change_url(stage):
    return reverse("admin:puzzles_stagelevel_change", args=[stage.pk])


def messages_on(client, list_name):
    """Messages queued by the previous request, read from the next page that shows them."""
    response = client.get(reverse(list_name))
    return [str(message) for message in response.context["messages"]]


def activated_stage(word):
    stage = StageLevelFactory(word=word, is_approved=True)
    assert activate_puzzle(stage).ok
    return stage


# --- saving through the form ------------------------------------------------------


def test_adding_an_approved_stage_runs_the_pipeline(staff_client, superuser, ref):
    response = staff_client.post(
        reverse(STAGE_ADD), stage_form(ref.words[0].text, is_approved="on")
    )
    assert response.status_code == 302
    stage = StageLevel.objects.get()
    assert stage.is_approved is True
    assert stage.number == 1
    assert stage.pipeline_status == PipelineStatus.READY
    assert stage.approved_by == superuser
    assert TargetIndex.objects.get().word == ref.words[0]
    texts = messages_on(staff_client, STAGE_LIST)
    assert any("activated as stage 1" in text for text in texts)


def test_adding_an_unapproved_stage_does_not_touch_the_pipeline(staff_client, ref, fake_embedder):
    staff_client.post(reverse(STAGE_ADD), stage_form("plainword"))
    stage = StageLevel.objects.get()
    assert stage.pipeline_status == PipelineStatus.PENDING
    assert stage.number is None
    assert not TargetIndex.objects.exists()
    assert fake_embedder.calls == []


def test_ticking_approved_on_an_existing_stage_runs_the_pipeline(staff_client, ref):
    stage = StageLevelFactory(word=ref.words[3])
    response = staff_client.post(change_url(stage), stage_form(ref.words[3].text, is_approved="on"))
    assert response.status_code == 302
    stage.refresh_from_db()
    assert (stage.is_approved, stage.number) == (True, 1)
    assert stage.pipeline_status == PipelineStatus.READY


def test_approving_a_new_word_embeds_it_and_indexes_it(staff_client, ref, fake_embedder):
    staff_client.post(reverse(STAGE_ADD), stage_form("plainword", is_approved="on"))
    assert fake_embedder.calls == [["plainword"]]
    assert TargetIndex.objects.get().ref_count == 31  # 30 reference words + the target


def test_activation_failure_reverts_approval_and_shows_the_error(staff_client):
    response = staff_client.post(reverse(STAGE_ADD), stage_form("plainword", is_approved="on"))
    assert response.status_code == 302  # the save itself succeeded
    stage = StageLevel.objects.get()
    assert stage.is_approved is False
    assert stage.pipeline_status == PipelineStatus.FAILED
    assert "no active dictionary" in stage.pipeline_error
    texts = messages_on(staff_client, STAGE_LIST)
    assert any("Activation failed" in t and "no active dictionary" in t for t in texts)


def test_the_list_shows_why_a_puzzle_failed(staff_client):
    StageLevelFactory(
        pipeline_status=PipelineStatus.FAILED, pipeline_error="IndexBuildError: no dictionary"
    )
    content = staff_client.get(reverse(STAGE_LIST)).content.decode()
    assert "IndexBuildError: no dictionary" in content


def test_changing_the_word_of_an_approved_stage_rebuilds_the_index(staff_client, ref):
    stage = activated_stage(ref.words[0])
    data = stage_form(ref.words[1].text, is_approved="on", number=str(stage.number))
    assert staff_client.post(change_url(stage), data).status_code == 302
    stage.refresh_from_db()
    assert (stage.word, stage.number, stage.is_approved) == (ref.words[1], 1, True)
    indexed = set(TargetIndex.objects.values_list("word_id", flat=True))
    assert indexed == {ref.words[0].pk, ref.words[1].pk}


def test_saving_other_fields_does_not_rebuild_the_index(staff_client, ref):
    stage = activated_stage(ref.words[0])
    before = TargetIndex.objects.get().built_at
    data = stage_form(
        ref.words[0].text, is_approved="on", number=str(stage.number), notes="checked"
    )
    assert staff_client.post(change_url(stage), data).status_code == 302
    stage.refresh_from_db()
    assert stage.notes == "checked"
    assert TargetIndex.objects.get().built_at == before


def test_unticking_approval_does_not_run_the_pipeline(staff_client, ref):
    stage = activated_stage(ref.words[0])
    before = TargetIndex.objects.get().built_at
    data = stage_form(ref.words[0].text, number=str(stage.number))  # no is_approved
    assert staff_client.post(change_url(stage), data).status_code == 302
    stage.refresh_from_db()
    assert stage.is_approved is False
    assert TargetIndex.objects.get().built_at == before


def test_clearing_the_number_of_an_approved_stage_assigns_a_new_one(staff_client, ref):
    first = activated_stage(ref.words[0])
    activated_stage(ref.words[1])
    data = stage_form(ref.words[0].text, is_approved="on", number="")
    assert staff_client.post(change_url(first), data).status_code == 302
    first.refresh_from_db()
    assert first.number == 3


def test_adding_an_approved_daily_runs_the_pipeline(staff_client, superuser, ref):
    data = {
        "date": "2026-02-01",
        "word_text": ref.words[0].text,
        "notes": "",
        "is_approved": "on",
    }
    assert staff_client.post(reverse(DAILY_ADD), data).status_code == 302
    daily = DailyChallenge.objects.get()
    assert daily.is_approved is True
    assert daily.pipeline_status == PipelineStatus.READY
    assert daily.approved_by == superuser
    assert TargetIndex.objects.get().word == ref.words[0]
    texts = messages_on(staff_client, DAILY_LIST)
    assert any("activated (index built" in text for text in texts)


# --- actions ----------------------------------------------------------------------


def run_action(client, action, list_name, puzzles):
    data = {"action": action, ACTION_CHECKBOX_NAME: [puzzle.pk for puzzle in puzzles]}
    return client.post(reverse(list_name), data, follow=True)


def texts_of(response):
    return [str(message) for message in response.context["messages"]]


def test_approve_selected_numbers_stages_in_creation_order_and_skips_approved(staff_client, ref):
    first = StageLevelFactory(word=ref.words[0])
    second = StageLevelFactory(word=ref.words[1])
    already = StageLevelFactory(word=ref.words[2], is_approved=True)

    response = run_action(staff_client, "approve_selected", STAGE_LIST, [second, already, first])

    for stage in (first, second, already):
        stage.refresh_from_db()
    assert (first.number, second.number) == (1, 2)
    assert first.pipeline_status == second.pipeline_status == PipelineStatus.READY
    assert already.pipeline_status == PipelineStatus.PENDING  # untouched
    texts = texts_of(response)
    assert any("2 approved" in t and "1 skipped (already approved)" in t for t in texts)


def test_approve_selected_reports_failures_without_using_up_numbers(staff_client, ref):
    good = StageLevelFactory(word=ref.words[0])
    bad = StageLevelFactory(word=WordFactory(text="rude", is_blocked=True))
    good_too = StageLevelFactory(word=ref.words[1])

    response = run_action(staff_client, "approve_selected", STAGE_LIST, [good, bad, good_too])

    for stage in (good, bad, good_too):
        stage.refresh_from_db()
    assert (good.number, bad.number, good_too.number) == (1, None, 2)
    assert (bad.is_approved, bad.pipeline_status) == (False, PipelineStatus.FAILED)
    texts = texts_of(response)
    assert any("2 approved" in t and "1 failed" in t for t in texts)
    assert any("rude" in t and "blocked" in t for t in texts)


def test_approve_selected_works_for_dailies(staff_client, ref):
    dailies = [DailyChallengeFactory(word=ref.words[k]) for k in range(2)]
    run_action(staff_client, "approve_selected", DAILY_LIST, dailies)
    for daily in dailies:
        daily.refresh_from_db()
        assert daily.is_approved is True
        assert daily.pipeline_status == PipelineStatus.READY
    assert TargetIndex.objects.count() == 2


def test_actions_refuse_more_than_the_batch_limit(staff_client, ref, settings):
    settings.ADMIN_BULK_LIMIT = 2
    stages = [StageLevelFactory(word=ref.words[k]) for k in range(3)]
    response = run_action(staff_client, "approve_selected", STAGE_LIST, stages)
    assert any("at most 2" in text.lower() for text in texts_of(response))
    assert not StageLevel.objects.filter(is_approved=True).exists()


def test_rerun_pipeline_rebuilds_approved_puzzles_and_skips_the_rest(staff_client, ref):
    approved = activated_stage(ref.words[0])
    unapproved = StageLevelFactory(word=ref.words[1])
    before = TargetIndex.objects.get().built_at

    response = run_action(staff_client, "rerun_pipeline", STAGE_LIST, [approved, unapproved])

    assert TargetIndex.objects.get(word=ref.words[0]).built_at > before
    assert not TargetIndex.objects.filter(word=ref.words[1]).exists()
    texts = texts_of(response)
    assert any("1 re-run" in t and "1 skipped (not approved)" in t for t in texts)


def test_a_failing_rerun_reverts_approval(staff_client, ref):
    stage = activated_stage(ref.words[0])
    ref.version.is_active = False
    ref.version.save()

    response = run_action(staff_client, "rerun_pipeline", STAGE_LIST, [stage])

    stage.refresh_from_db()
    assert (stage.is_approved, stage.pipeline_status) == (False, PipelineStatus.FAILED)
    texts = texts_of(response)
    assert any("1 failed" in text for text in texts)
    assert any("no active dictionary" in text for text in texts)
