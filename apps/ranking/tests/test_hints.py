import random

import numpy as np
import pytest

from apps.core.exceptions import HintUnavailable
from apps.ranking.hints import pick_hint
from apps.ranking.service import LoadedIndex, neighbor_word_ids

TARGET_ID = 1000


def make_index(size: int = 1500) -> LoadedIndex:
    """Strictly decreasing similarities, so the word at position p has rank p + 1."""
    return LoadedIndex(
        index_id=1,
        target_word_id=TARGET_ID,
        word_ids=np.arange(TARGET_ID, TARGET_ID + size, dtype=np.int32),
        sims=(1.0 - np.arange(size) * 1e-4).astype(np.float32),
    )


def word_id(rank: int) -> int:
    return TARGET_ID + rank - 1


# --- no guesses yet ---------------------------------------------------------------


@pytest.mark.parametrize("seed", range(20))
def test_first_hint_has_a_rank_between_200_and_1000(seed):
    hint = pick_hint(make_index(), None, [], random.Random(seed))
    assert 200 <= hint.rank <= 1000
    assert hint.word_id == word_id(hint.rank)
    assert hint.word_id != TARGET_ID


def test_first_hint_is_reproducible_for_a_seed():
    first = pick_hint(make_index(), None, [], random.Random(7))
    second = pick_hint(make_index(), None, [], random.Random(7))
    assert first == second


def test_first_hint_skips_guessed_words():
    window = {word_id(rank) for rank in range(200, 1001)}
    guessed = window - {word_id(501)}
    assert pick_hint(make_index(), None, guessed, random.Random(0)).rank == 501


def test_first_hint_with_the_whole_window_guessed_is_unavailable():
    guessed = {word_id(rank) for rank in range(200, 1001)}
    with pytest.raises(HintUnavailable):
        pick_hint(make_index(), None, guessed, random.Random(0))


def test_first_hint_in_a_tiny_dictionary_falls_back_to_any_non_target_word():
    hint = pick_hint(make_index(50), None, [], random.Random(3))
    assert 2 <= hint.rank <= 50
    assert hint.word_id != TARGET_ID


def test_an_index_with_only_the_target_has_no_hint():
    with pytest.raises(HintUnavailable):
        pick_hint(make_index(1), None, [], random.Random(0))


# --- with guesses -----------------------------------------------------------------


@pytest.mark.parametrize(("best_rank", "expected_rank"), [(100, 50), (1000, 500), (7, 3), (4, 2)])
def test_hint_aims_at_half_the_best_rank(best_rank, expected_rank):
    hint = pick_hint(make_index(), best_rank, [], random.Random(0))
    assert hint.rank == expected_rank
    assert hint.word_id == word_id(expected_rank)


@pytest.mark.parametrize("best_rank", [1, 2])
def test_one_step_away_has_no_hint(best_rank):
    with pytest.raises(HintUnavailable) as raised:
        pick_hint(make_index(), best_rank, [], random.Random(0))
    assert raised.value.code == "hint_unavailable"
    assert "one step away" in raised.value.message


def test_best_rank_three_hints_rank_two():
    hint = pick_hint(make_index(), 3, [], random.Random(0))
    assert hint.rank == 2


def test_best_rank_three_with_rank_two_already_guessed_is_unavailable():
    with pytest.raises(HintUnavailable):
        pick_hint(make_index(), 3, [word_id(2)], random.Random(0))


def test_guessed_words_are_skipped_by_walking_outward():
    hint = pick_hint(make_index(), 100, [word_id(50)], random.Random(0))
    assert hint.rank in (49, 51)
    hint = pick_hint(make_index(), 100, [word_id(50), word_id(51), word_id(49)], random.Random(0))
    assert hint.rank in (48, 52)


def test_everything_closer_than_the_best_guess_already_guessed_is_unavailable():
    guessed = [word_id(rank) for rank in range(2, 20)]
    with pytest.raises(HintUnavailable):
        pick_hint(make_index(), 20, guessed, random.Random(0))


@pytest.mark.parametrize("best_rank", [3, 4, 5, 10, 57, 500, 1499, 5000])
def test_a_hint_is_always_closer_than_the_best_guess_and_never_the_target(best_rank):
    index = make_index()
    rng = random.Random(best_rank)
    for _ in range(25):
        window = range(2, min(best_rank, index.ref_count + 1))
        guessed = {word_id(rank) for rank in window if rng.random() < 0.4}
        try:
            hint = pick_hint(index, best_rank, guessed, rng)
        except HintUnavailable:
            continue
        assert 2 <= hint.rank < best_rank
        assert hint.word_id not in guessed
        assert hint.word_id != TARGET_ID


def test_neighbor_ids_skip_the_target_wherever_it_sits():
    index = make_index(20)
    assert neighbor_word_ids(index, 5) == [word_id(rank) for rank in range(2, 7)]
