import math

import pytest

from apps.ranking.exceptions import MissingEmbedding
from apps.ranking.similarity import reference_similarities, similarity_to_target
from apps.ranking.tests.helpers import make_reference_set, make_word
from apps.words.tests.factories import WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db


def test_similarity_follows_the_geometry():
    ref = make_reference_set(10)
    value = similarity_to_target(ref.words[0].pk, ref.words[3].pk)
    assert value == pytest.approx(math.cos(3 * ref.step), abs=1e-6)


def test_similarity_to_itself_is_one():
    ref = make_reference_set(3)
    value = similarity_to_target(ref.words[1].pk, ref.words[1].pk)
    assert value == pytest.approx(1.0, abs=1e-6)


def test_word_without_a_vector_raises():
    ref = make_reference_set(3)
    with pytest.raises(MissingEmbedding):
        similarity_to_target(ref.words[0].pk, WordFactory().pk)


def test_vectors_of_other_models_are_ignored():
    ref = make_reference_set(3)
    other = WordFactory()
    WordEmbeddingFactory(word=other, model_key="old-model")
    with pytest.raises(MissingEmbedding):
        similarity_to_target(ref.words[0].pk, other.pk)


def test_reference_similarities_are_best_first_and_reference_only():
    ref = make_reference_set(10)
    make_word("outsider", 0.01, is_reference=False)
    rows = reference_similarities(ref.words[0].pk)
    assert [word_id for word_id, _ in rows] == [word.pk for word in ref.words]
    sims = [sim for _, sim in rows]
    assert sims == sorted(sims, reverse=True)


def test_reference_similarities_limit():
    ref = make_reference_set(10)
    rows = reference_similarities(ref.words[0].pk, limit=3)
    assert [word_id for word_id, _ in rows] == [word.pk for word in ref.words[:3]]


def test_reference_similarities_of_a_target_without_a_vector_is_empty():
    make_reference_set(5)
    assert reference_similarities(WordFactory().pk) == []


def test_builder_query_and_runtime_helper_agree_exactly():
    """The core invariant of D-011: the same expression gives bit-identical values."""
    ref = make_reference_set(30)
    target = ref.words[4]
    rows = reference_similarities(target.pk)
    assert len(rows) == 30
    for word_id, similarity in rows:
        assert similarity == similarity_to_target(target.pk, word_id)
