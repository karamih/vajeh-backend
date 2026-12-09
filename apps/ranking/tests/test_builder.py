import numpy as np
import pytest
from django.conf import settings

from apps.core.exceptions import EmbeddingModelMismatch
from apps.ranking.builder import build_target_index
from apps.ranking.exceptions import IndexBuildError
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set, make_word
from apps.words.models import Word
from apps.words.tests.factories import DictionaryVersionFactory, WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db


def unpack(index: TargetIndex) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.frombuffer(bytes(index.word_ids), dtype="<i4"),
        np.frombuffer(bytes(index.sims), dtype="<f4"),
    )


def test_index_is_sorted_by_similarity_with_the_target_first():
    ref = make_reference_set(40)
    index = build_target_index(ref.words[0])
    ids, sims = unpack(index)

    assert list(ids) == [word.pk for word in ref.words]
    assert sims[0] == 1.0
    assert np.all(np.diff(sims) < 0)
    np.testing.assert_allclose(sims, np.cos(np.arange(40) * ref.step), atol=1e-5)

    assert index.ref_count == 40
    assert index.dictionary_version == ref.version
    assert index.model_key == settings.EMBEDDING_MODEL_KEY
    assert index.build_ms >= 0
    assert index.is_stale is False


def test_target_is_never_duplicated():
    ref = make_reference_set(20)
    ids, _ = unpack(build_target_index(ref.words[7]))
    assert len(set(ids)) == len(ids) == 20
    assert ids[0] == ref.words[7].pk


def test_target_that_is_not_a_reference_word_is_inserted_first():
    ref = make_reference_set(40)
    target = make_word("outsider", 0.3 * ref.step, is_reference=False)
    index = build_target_index(target)
    ids, sims = unpack(index)

    assert index.ref_count == 41
    assert ids[0] == target.pk
    assert sims[0] == 1.0
    assert list(ids[1:]) == [word.pk for word in ref.words]
    assert np.all(np.diff(sims) < 0)


def test_a_target_without_a_vector_is_embedded_exactly_once(fake_embedder):
    make_reference_set(10)
    target = WordFactory(text="plainword")
    index = build_target_index(target)
    assert fake_embedder.calls == [["plainword"]]
    assert index.ref_count == 11
    assert unpack(index)[0][0] == target.pk


def test_a_target_that_already_has_a_vector_makes_no_provider_call(fake_embedder):
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    assert fake_embedder.calls == []


def test_rebuilding_updates_the_row_in_place():
    ref = make_reference_set(10)
    first = build_target_index(ref.words[0])
    second = build_target_index(ref.words[0])
    assert TargetIndex.objects.count() == 1
    assert second.pk == first.pk
    assert second.built_at > first.built_at


def test_each_target_gets_its_own_index():
    ref = make_reference_set(10)
    build_target_index(ref.words[0])
    build_target_index(ref.words[1])
    assert TargetIndex.objects.count() == 2


def test_no_active_dictionary_is_an_error():
    ref = make_reference_set(10, active=False)
    with pytest.raises(IndexBuildError, match="no active dictionary"):
        build_target_index(ref.words[0])
    assert not TargetIndex.objects.exists()


def test_no_reference_vectors_is_an_error():
    DictionaryVersionFactory(is_active=True)
    word = WordEmbeddingFactory(word=WordFactory()).word
    assert Word.objects.filter(is_reference=True).count() == 0
    with pytest.raises(IndexBuildError, match="no reference words"):
        build_target_index(word)


def test_a_dictionary_built_with_another_model_is_refused():
    DictionaryVersionFactory(is_active=True, model_key="some-other-model")
    word = WordEmbeddingFactory(word=WordFactory()).word
    with pytest.raises(EmbeddingModelMismatch):
        build_target_index(word)
    assert not TargetIndex.objects.exists()
