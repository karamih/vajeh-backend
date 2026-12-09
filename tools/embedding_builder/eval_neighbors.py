"""Print the nearest neighbors of sample words from a built dictionary (human quality gate).

uv run python eval_neighbors.py out/dict-v1 --samples ocean king happy
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import numpy as np


def neighbors(
    words: Sequence[str], matrix: np.ndarray, word: str, top: int = 20
) -> list[tuple[str, float]]:
    """Top-`top` most similar words to `word` (itself excluded). KeyError if unknown."""
    index = words.index(word) if isinstance(words, list) else list(words).index(word)
    sims = matrix @ matrix[index]
    sims[index] = -np.inf
    k = min(top, len(words) - 1)
    if k <= 0:
        return []
    best = np.argpartition(-sims, k - 1)[:k]
    order = best[np.argsort(-sims[best])]
    return [(words[int(i)], float(sims[i])) for i in order]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("directory", help="dictionary directory (words.txt + embeddings.f32.npy)")
    parser.add_argument("--samples", nargs="+", default=["ocean", "king", "happy"])
    parser.add_argument("--top", type=int, default=20)
    args = parser.parse_args(argv)

    directory = Path(args.directory)
    words = directory.joinpath("words.txt").read_text(encoding="utf-8").split()
    matrix = np.load(directory / "embeddings.f32.npy")
    print(f"{len(words)} words, {matrix.shape[1]} dims")
    for sample in args.samples:
        print(f"\n== {sample}")
        try:
            rows = neighbors(words, matrix, sample.lower(), args.top)
        except ValueError:
            print("  (not in this dictionary)")
            continue
        for rank, (word, sim) in enumerate(rows, start=1):
            print(f"  {rank:>2}. {word:<18} {sim:.3f}")


if __name__ == "__main__":
    main()
