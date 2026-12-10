"""Rank parity check: the ranking engine against numpy brute force (Phase 04).

Used by the `check_rank_parity` management command and by tests. Reads the real stored
vectors, so it also verifies what the import and the index builder actually wrote.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

import numpy as np
from django.conf import settings

from apps.core.exceptions import DomainError, HintUnavailable
from apps.ranking.builder import build_target_index
from apps.ranking.hints import pick_hint
from apps.ranking.models import TargetIndex
from apps.ranking.service import LoadedIndex, get_loaded_index, rank_guess
from apps.words.models import Word, WordEmbedding
from apps.words.services import get_or_embed_word

# numpy (float32 matmul) and pgvector round differently in the last bits, so brute-force ranks
# are compared as a band: words closer than BAND to the guess may sit on either side of it.
BAND = 1e-5
HINT_BEST_RANKS = (None, 5000, 300, 20, 3)


class ParityError(Exception):
    """The check cannot run (unknown target, nothing imported, no index...)."""


@dataclass
class TargetReport:
    word: str
    ref_count: int
    build_ms: int
    reference_checked: int = 0
    index_exact: int = 0  # engine rank == rank derived from the index positions
    brute_in_band: int = 0
    brute_exact: int = 0  # engine rank == numpy rank without any tolerance
    other_checked: int = 0
    other_in_band: int = 0
    hints_checked: int = 0
    hints_unavailable: int = 0
    rank_ms: list[float] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


@dataclass
class ParityReport:
    reference_words: int
    targets: list[TargetReport] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def failures(self) -> list[str]:
        return [failure for target in self.targets for failure in target.failures]

    @property
    def ok(self) -> bool:
        return not self.failures


def brute_force_band(sims: np.ndarray, similarity: float, extra: int = 0) -> tuple[int, int]:
    """Lowest and highest rank a guess can have given float noise of +-BAND.

    `sims` are the numpy similarities of all reference words to the target; `extra` is 1 when
    the target is not itself a reference word (the index adds it with similarity 1.0).
    Only the target has rank 1, so both ends are clamped to 2.
    """
    low = 1 + extra + int(np.count_nonzero(sims > similarity + BAND))
    high = 1 + extra + int(np.count_nonzero(sims > similarity - BAND))
    return max(2, low), max(2, high)


def exact_brute_rank(sims: np.ndarray, similarity: float, extra: int = 0) -> int:
    return max(2, 1 + extra + int(np.count_nonzero(sims > similarity)))


def index_position_rank(index: LoadedIndex, position: int) -> int:
    """The rank a reference word must have, read from the stored index (ties share a rank)."""
    return max(2, 1 + int(np.count_nonzero(index.sims > index.sims[position])))


def load_reference_matrix() -> tuple[np.ndarray, np.ndarray]:
    """(word ids, N x dim float32 matrix) of every reference word with a vector."""
    rows = WordEmbedding.objects.filter(
        model_key=settings.EMBEDDING_MODEL_KEY, word__is_reference=True
    ).order_by("word_id")
    count = rows.count()
    ids = np.empty(count, dtype=np.int64)
    matrix = np.empty((count, settings.EMBEDDING_DIM), dtype=np.float32)
    position = 0
    for word_id, vector in rows.values_list("word_id", "vector").iterator(chunk_size=5000):
        if position >= count:
            break
        ids[position] = word_id
        matrix[position] = vector
        position += 1
    return ids[:position], matrix[:position]


def vector_of(word_id: int) -> np.ndarray:
    vector = (
        WordEmbedding.objects.filter(word_id=word_id, model_key=settings.EMBEDDING_MODEL_KEY)
        .values_list("vector", flat=True)
        .first()
    )
    if vector is None:
        raise ParityError(f"word {word_id} has no vector under the active model")
    return np.asarray(vector, dtype=np.float32)


def _other_words(rng: random.Random, count: int, exclude_id: int | None = None) -> list[Word]:
    """Random valid words that are not in the reference set (embedded on demand)."""
    if count <= 0:
        return []
    pool = list(
        Word.objects.filter(is_reference=False, is_blocked=False)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    chosen = rng.sample(pool, min(count, len(pool)))
    words = Word.objects.in_bulk(chosen)
    return [words[pk] for pk in chosen if pk != exclude_id]


def run_parity(
    target_texts: list[str],
    *,
    reference_samples: int = 200,
    other_samples: int = 50,
    seed: int = 1,
    rebuild: bool = True,
) -> ParityReport:
    """Check the ranking engine for each target word. Raises ParityError if it cannot run."""
    rng = random.Random(seed)
    ref_ids, matrix = load_reference_matrix()
    if len(ref_ids) == 0:
        raise ParityError(
            "no reference vectors under the active model: import and activate a dictionary first"
        )
    row_of = {int(word_id): row for row, word_id in enumerate(ref_ids)}
    report = ParityReport(reference_words=len(ref_ids))
    embedder_available = True

    for text in target_texts:
        word = Word.objects.filter(text=text).first()
        if word is None:
            raise ParityError(f"unknown target word {text!r}")
        if rebuild:
            row = build_target_index(word, context="rebuild")
        else:
            row = TargetIndex.objects.defer("word_ids", "sims").filter(word=word).first()
            if row is None:
                raise ParityError(f"{text!r} has no target index (run without --keep-indexes)")
        target = TargetReport(word=text, ref_count=row.ref_count, build_ms=row.build_ms)
        report.targets.append(target)
        try:
            loaded = get_loaded_index(word.pk)
        except DomainError as exc:
            target.failures.append(f"{text}: index unusable ({exc.code})")
            continue

        target_vector = matrix[row_of[word.pk]] if word.pk in row_of else vector_of(word.pk)
        brute = matrix @ target_vector
        extra = 0 if word.pk in row_of else 1
        position_of = {int(word_id): pos for pos, word_id in enumerate(loaded.word_ids)}

        rows = [r for r in range(len(ref_ids)) if int(ref_ids[r]) != word.pk]
        chosen = rng.sample(rows, min(reference_samples, len(rows)))
        if chosen:
            rank_guess(word.pk, int(ref_ids[chosen[0]]))  # warm the index cache
        for r in chosen:
            _check_reference_guess(target, word, loaded, brute, extra, position_of, ref_ids, r)

        if other_samples > 0 and embedder_available:
            for other in _other_words(rng, other_samples, exclude_id=word.pk):
                try:
                    _, embedding, _ = get_or_embed_word(other.text, context="rebuild")
                except DomainError as exc:
                    report.notes.append(f"other words skipped: {exc.message}")
                    embedder_available = False
                    break
                _check_other_guess(
                    target, word, brute, extra, target_vector, other, embedding.word_id
                )
        _check_hints(target, word, loaded, rng)
    return report


def _timed_rank(target: TargetReport, target_word_id: int, guess_word_id: int):
    started = time.perf_counter()
    result = rank_guess(target_word_id, guess_word_id)
    target.rank_ms.append((time.perf_counter() - started) * 1000)
    return result


def _check_reference_guess(target, word, loaded, brute, extra, position_of, ref_ids, r) -> None:
    guess_id = int(ref_ids[r])
    guess = _timed_rank(target, word.pk, guess_id)
    target.reference_checked += 1

    position = position_of.get(guess_id)
    if position is None:
        target.failures.append(f"{word.text}/{guess_id}: reference word missing from the index")
    elif guess.rank == index_position_rank(loaded, position):
        target.index_exact += 1
    else:
        target.failures.append(
            f"{word.text}/{guess_id}: rank {guess.rank} but index position says "
            f"{index_position_rank(loaded, position)}"
        )

    similarity = float(brute[r])
    low, high = brute_force_band(brute, similarity, extra)
    if low <= guess.rank <= high:
        target.brute_in_band += 1
        target.brute_exact += int(guess.rank == exact_brute_rank(brute, similarity, extra))
    else:
        target.failures.append(
            f"{word.text}/{guess_id}: rank {guess.rank} outside brute-force band [{low}, {high}]"
        )


def _check_other_guess(target, word, brute, extra, target_vector, other, other_id) -> None:
    guess = _timed_rank(target, word.pk, other_id)
    target.other_checked += 1
    similarity = float(vector_of(other_id) @ target_vector)
    low, high = brute_force_band(brute, similarity, extra)
    if low <= guess.rank <= high:
        target.other_in_band += 1
    else:
        target.failures.append(
            f"{word.text}/{other.text}: rank {guess.rank} outside brute-force band [{low}, {high}]"
        )


def _check_hints(target, word, loaded, rng) -> None:
    for best_rank in HINT_BEST_RANKS:
        try:
            hint = pick_hint(loaded, best_rank, [], rng)
        except HintUnavailable:
            target.hints_unavailable += 1
            continue
        target.hints_checked += 1
        actual = rank_guess(word.pk, hint.word_id).rank
        problems = []
        if actual != hint.rank:
            problems.append(f"hint rank {hint.rank} but guessing it gives {actual}")
        if hint.rank < 2:
            problems.append("hint is the target")
        if best_rank is not None and hint.rank >= best_rank:
            problems.append(f"hint rank {hint.rank} is not closer than best rank {best_rank}")
        if best_rank is None and loaded.ref_count > 1000 and not 200 <= hint.rank <= 1000:
            problems.append(f"first hint rank {hint.rank} is outside 200-1000")
        for problem in problems:
            target.failures.append(f"{word.text}/hint(best={best_rank}): {problem}")
