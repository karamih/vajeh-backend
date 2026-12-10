import pytest

from apps.ranking.builder import build_target_index
from apps.ranking.maintenance import find_stale_word_ids, rebuild_target_indexes
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set
from apps.words.tests.factories import DictionaryVersionFactory, WordFactory

pytestmark = pytest.mark.django_db


def switch_dictionary(ref):
    """Deactivate the reference set's dictionary and activate a new one."""
    ref.version.is_active = False
    ref.version.save()
    return DictionaryVersionFactory(is_active=True)


def test_missing_indexes_are_stale():
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    build_target_index(ref.words[1])
    ids = [word.pk for word in ref.words[:3]]
    assert find_stale_word_ids(ids) == {ref.words[2].pk}


def test_indexes_of_an_inactive_dictionary_are_stale():
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    build_target_index(ref.words[1])
    switch_dictionary(ref)
    ids = [ref.words[0].pk, ref.words[1].pk]
    assert find_stale_word_ids(ids) == set(ids)


def test_indexes_built_for_another_model_are_stale():
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    TargetIndex.objects.update(model_key="other-model")
    assert find_stale_word_ids([ref.words[0].pk]) == {ref.words[0].pk}


def test_empty_input_has_nothing_stale():
    assert find_stale_word_ids([]) == set()


def test_rebuild_after_a_dictionary_switch():
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    new_version = switch_dictionary(ref)

    report = rebuild_target_indexes([ref.words[0]])

    assert [word for word, _ in report.built] == [ref.words[0]]
    assert report.failed == []
    assert TargetIndex.objects.get().dictionary_version == new_version
    assert find_stale_word_ids([ref.words[0].pk]) == set()


def test_a_failing_word_does_not_stop_the_others(fake_embedder, monkeypatch):
    ref = make_reference_set(10)
    bad = WordFactory(text="plainword")

    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)

    report = rebuild_target_indexes([ref.words[0], bad, ref.words[1]])

    assert [word.pk for word, _ in report.built] == [ref.words[0].pk, ref.words[1].pk]
    assert len(report.failed) == 1
    failed_word, error = report.failed[0]
    assert failed_word == bad
    assert "model exploded" in error


def test_progress_is_reported_for_every_word():
    ref = make_reference_set(10)
    events = []
    rebuild_target_indexes(
        ref.words[:3],
        on_progress=lambda position, total, word, ms, error: events.append(
            (position, total, word.text, error)
        ),
    )
    assert events == [
        (1, 3, ref.words[0].text, None),
        (2, 3, ref.words[1].text, None),
        (3, 3, ref.words[2].text, None),
    ]
