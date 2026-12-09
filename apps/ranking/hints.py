import random
from collections.abc import Iterable
from dataclasses import dataclass

from apps.core.exceptions import HintUnavailable
from apps.ranking.service import LoadedIndex, rank_from_similarity

RANDOM_HINT_FIRST_RANK = 200
RANDOM_HINT_LAST_RANK = 1000


@dataclass(frozen=True)
class Hint:
    word_id: int
    rank: int
    similarity: float


def pick_hint(
    index: LoadedIndex,
    best_rank: int | None,
    guessed_word_ids: Iterable[int],
    rng: random.Random,
) -> Hint:
    """Choose a word closer than the player's best guess (01-PRODUCT-SPEC section 2.2).

    - no guesses yet (best_rank None): a random word with rank in [200, 1000]
    - best_rank <= 2: HintUnavailable ("You're one step away!")
    - otherwise: aim at rank max(2, best_rank // 2) and walk outward to the nearest word that
      is not yet guessed and has rank in [2, best_rank - 1]
    Raises HintUnavailable when no such word is left.
    """
    guessed = set(guessed_word_ids)
    if best_rank is None:
        position = _random_position(index, guessed, rng)
    else:
        if best_rank <= 2:
            raise HintUnavailable("You're one step away!")
        position = _closer_position(index, best_rank, guessed)
    if position is None:
        raise HintUnavailable()
    similarity = float(index.sims[position])
    return Hint(
        word_id=int(index.word_ids[position]),
        rank=rank_from_similarity(index, similarity),
        similarity=similarity,
    )


def _random_position(index: LoadedIndex, guessed: set[int], rng: random.Random) -> int | None:
    last = index.ref_count - 1
    low, high = RANDOM_HINT_FIRST_RANK - 1, min(RANDOM_HINT_LAST_RANK - 1, last)
    if low > high:  # dictionaries smaller than 200 words (tests only): any non-target word
        low, high = 1, last
    candidates = [
        position
        for position in range(low, high + 1)
        if int(index.word_ids[position]) not in guessed
    ]
    return rng.choice(candidates) if candidates else None


def _closer_position(index: LoadedIndex, best_rank: int, guessed: set[int]) -> int | None:
    high = min(best_rank - 2, index.ref_count - 1)  # position of rank best_rank - 1
    if high < 1:
        return None
    target_rank = max(2, best_rank // 2)
    start = min(max(target_rank - 1, 1), high)
    for offset in range(max(high - start, start - 1) + 1):
        for position in {start + offset, start - offset}:
            if 1 <= position <= high and int(index.word_ids[position]) not in guessed:
                return position
    return None
