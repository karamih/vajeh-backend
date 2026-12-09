import logging

import numpy as np
import pytest

from apps.core.exceptions import IndexStale
from apps.ranking import service
from apps.ranking.builder import build_target_index
from apps.ranking.models import TargetIndex
from apps.ranking.service import (
    LoadedIndex,
    get_loaded_index,
    neighbor_word_ids,
    neighbor_words,
    proximity,
    rank_from_similarity,
    rank_guess,
)
from apps.ranking.tests.factories import TargetIndexFactory, pack_ids, pack_sims
from apps.ranking.tests.helpers import angle_vector, make_reference_set, make_word
from apps.words.models import WordEmbedding
from apps.words.tests.factories import DictionaryVersionFactory

pytestmark = pytest.mark.django_db

N = 40


@pytest.fixture
def ref():
    """40 reference words (words[k] at angle k * 0.07) with words[0] as the indexed target."""
    reference_set = make_reference_set(N)
    build_target_index(reference_set.words[0])
    return reference_set


# --- ranks ------------------------------------------------------------------------


def test_the_target_has_rank_one(ref):
    result = rank_guess(ref.words[0].pk, ref.words[0].pk)
    assert (result.rank, result.similarity, result.proximity) == (1, 1.0, 1.0)


def test_reference_word_ranks_follow_the_similarity_order(ref):
    ranks = [rank_guess(ref.words[0].pk, word.pk).rank for word in ref.words]
    assert ranks == list(range(1, N + 1))


def test_proximity_decreases_with_rank(ref):
    values = [rank_guess(ref.words[0].pk, word.pk).proximity for word in ref.words]
    assert values[0] == 1.0
    assert all(0.0 <= value <= 1.0 for value in values)
    assert all(a > b for a, b in zip(values, values[1:], strict=False))
    assert values[-1] == pytest.approx(0.0, abs=1e-9)  # rank == ref_count


@pytest.mark.parametrize("k", [0, 5, 20, 38])
def test_a_non_reference_word_ranks_between_its_neighbours(ref, k):
    guess = make_word("midword", (k + 0.5) * ref.step)
    assert rank_guess(ref.words[0].pk, guess.pk).rank == k + 2


def test_a_non_reference_word_farther_than_everything_ranks_last(ref):
    guess = make_word("farword", 3.1)
    result = rank_guess(ref.words[0].pk, guess.pk)
    assert result.rank == N + 1
    assert result.proximity == 0.0


def test_only_the_target_can_have_rank_one(ref):
    twin = make_word("twinword", 0.0)  # same vector as the target
    assert rank_guess(ref.words[0].pk, twin.pk).rank == 2


def test_ranks_match_a_numpy_brute_force(ref):
    target = np.array(angle_vector(0.0))
    matrix = np.array([angle_vector(k * ref.step) for k in range(N)])
    reference_sims = matrix @ target

    for index, theta in enumerate([0.2, 1.3, 2.05, 2.7, 3.1]):
        guess = make_word(f"probe{chr(97 + index)}", theta)
        similarity = float(np.array(angle_vector(theta)) @ target)
        expected = max(2, 1 + int((reference_sims > similarity).sum()))
        assert rank_guess(ref.words[0].pk, guess.pk).rank == expected

    for k, word in enumerate(ref.words[1:], start=1):
        expected = 1 + int((reference_sims > reference_sims[k]).sum())
        assert rank_guess(ref.words[0].pk, word.pk).rank == expected


# --- rank_from_similarity and proximity (pure) ------------------------------------


def synthetic_index(sims: list[float]) -> LoadedIndex:
    count = len(sims)
    return LoadedIndex(
        index_id=1,
        target_word_id=100,
        word_ids=np.arange(100, 100 + count, dtype=np.int32),
        sims=np.array(sims, dtype=np.float32),
    )


@pytest.mark.parametrize(
    ("similarity", "expected_rank"),
    [
        (1.0, 2),  # the target's own similarity still never yields rank 1 for another word
        (0.95, 2),
        (0.85, 3),
        (0.8, 3),  # tie with positions 2 and 3: both share rank 3
        (0.75, 5),
        (0.7, 5),
        (0.1, 6),  # below every entry
    ],
)
def test_rank_from_similarity_counts_strictly_greater_entries(similarity, expected_rank):
    index = synthetic_index([1.0, 0.9, 0.8, 0.8, 0.7])
    assert rank_from_similarity(index, similarity) == expected_rank


def test_proximity_formula():
    assert proximity(1, 50_000) == 1.0
    assert proximity(50_000, 50_000) == pytest.approx(0.0, abs=1e-12)
    assert proximity(223, 50_000) == pytest.approx(0.5, abs=0.01)
    assert proximity(60_000, 50_000) == 0.0  # beyond the dictionary: clamped
    assert proximity(5, 1) == 0.0  # degenerate dictionary


def test_proximity_is_monotonic():
    values = [proximity(rank, 50_000) for rank in (1, 2, 10, 100, 1_000, 10_000, 50_000)]
    assert values == sorted(values, reverse=True)


# --- staleness --------------------------------------------------------------------


def test_inactive_dictionary_makes_the_index_stale(ref, caplog):
    ref.version.is_active = False
    ref.version.save()
    with caplog.at_level(logging.WARNING), pytest.raises(IndexStale) as raised:
        rank_guess(ref.words[0].pk, ref.words[1].pk)
    assert raised.value.code == "index_stale"
    assert raised.value.http_status == 503
    assert "stale" in caplog.text


def test_an_index_from_an_older_dictionary_is_stale(ref):
    ref.version.is_active = False
    ref.version.save()
    DictionaryVersionFactory(is_active=True)
    with pytest.raises(IndexStale):
        get_loaded_index(ref.words[0].pk)


def test_a_word_without_an_index_is_stale(ref, caplog):
    with caplog.at_level(logging.WARNING), pytest.raises(IndexStale):
        get_loaded_index(ref.words[5].pk)
    assert "no target index" in caplog.text


def test_an_index_built_for_another_model_is_stale(ref):
    TargetIndex.objects.update(model_key="other-model")
    with pytest.raises(IndexStale):
        get_loaded_index(ref.words[0].pk)


@pytest.mark.parametrize(
    "overrides",
    [
        {"sims": pack_sims([1.0, 0.5])},  # fewer similarities than ids
        {"sims": pack_sims([0.5, 1.0, 0.25])},  # not sorted
        {"ref_count": 5},  # count disagrees with the arrays
        {"word_ids": b"", "sims": b"", "ref_count": 0},  # empty
    ],
    ids=["length_mismatch", "unsorted", "wrong_count", "empty"],
)
def test_corrupt_indexes_are_refused(overrides):
    version = DictionaryVersionFactory(is_active=True)
    fields = {"word_ids": pack_ids([1, 2, 3]), **overrides}
    index = TargetIndexFactory(dictionary_version=version, **fields)
    with pytest.raises(IndexStale):
        get_loaded_index(index.word_id)


# --- cache ------------------------------------------------------------------------


def test_the_index_is_loaded_once_and_reused(ref):
    rank_guess(ref.words[0].pk, ref.words[1].pk)
    rank_guess(ref.words[0].pk, ref.words[2].pk)
    info = service._load_arrays.cache_info()
    assert (info.misses, info.hits) == (1, 1)


def test_rebuilding_invalidates_the_cache(ref):
    target = ref.words[0]
    assert rank_guess(target.pk, ref.words[1].pk).rank == 2
    for word, k in ((ref.words[1], 2), (ref.words[2], 1)):  # swap two words' positions
        WordEmbedding.objects.filter(word=word).update(vector=angle_vector(k * ref.step))
    build_target_index(target)
    assert rank_guess(target.pk, ref.words[1].pk).rank == 3
    assert rank_guess(target.pk, ref.words[2].pk).rank == 2


def test_a_warm_guess_costs_two_queries(ref, django_assert_num_queries):
    rank_guess(ref.words[0].pk, ref.words[1].pk)  # warm the cache
    with django_assert_num_queries(2):
        rank_guess(ref.words[0].pk, ref.words[2].pk)


# --- neighbors --------------------------------------------------------------------


def test_neighbors_exclude_the_target_and_follow_rank_order(ref):
    index = get_loaded_index(ref.words[0].pk)
    assert neighbor_word_ids(index, 5) == [word.pk for word in ref.words[1:6]]
    assert neighbor_words(index, 5) == [word.text for word in ref.words[1:6]]


def test_neighbors_are_capped_by_the_index_size(ref):
    index = get_loaded_index(ref.words[0].pk)
    assert len(neighbor_word_ids(index, 1000)) == N - 1
    assert neighbor_word_ids(index, 0) == []
