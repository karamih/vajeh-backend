"""Create the Vajeh word lists from wordfreq (offline).

    uv run python prepare_wordlist.py --out data

Outputs (in --out):
    reference_50k.txt   one word per line, most frequent first (rank dictionary R)
    valid_200k.txt      "word<TAB>zipf" per line, most frequent first (superset of R)

The reference list is always the first N lines of the valid list, so R is a subset by design.
The blocklist (blocklist.txt next to this script, committed to git) is applied to BOTH lists:
a blocked word is simply not part of the game.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

WORD_RE = re.compile(r"[a-z]{2,20}")
REPEAT_RE = re.compile(r"(.)\1{2,}")  # aaa, zzzz: tokenizer noise
VOWELS = frozenset("aeiouy")
BLOCKLIST_PATH = Path(__file__).resolve().parent / "blocklist.txt"
BLOCKLIST_TEMPLATE = """\
# Vajeh blocklist: one lowercase word per line. Text after # is a comment.
# Listed words are removed from BOTH word lists (they behave as "word not found").
# After editing, re-run prepare_wordlist.py and rebuild the dictionary.
"""


def label(count: int) -> str:
    """50000 -> '50k', 1234 -> '1234' (used in output file names)."""
    return f"{count // 1000}k" if count % 1000 == 0 else str(count)


def load_blocklist(path: Path) -> set[str]:
    if not path.exists():
        return set()
    words: set[str] = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        text = line.split("#")[0].strip().lower()
        if text:
            words.add(text)
    return words


def filter_candidates(
    candidates: Iterable[str], blocklist: set[str], *, require_vowel: bool = True
) -> tuple[list[str], Counter[str]]:
    """Keep playable words in input order. Returns (kept, why-dropped counts)."""
    kept: list[str] = []
    seen: set[str] = set()
    dropped: Counter[str] = Counter()
    for word in candidates:
        if not WORD_RE.fullmatch(word):
            dropped["format"] += 1
        elif word in seen:
            dropped["duplicate"] += 1
        elif require_vowel and not VOWELS.intersection(word):
            dropped["no_vowel"] += 1
        elif REPEAT_RE.search(word):
            dropped["repeated_letter"] += 1
        elif word in blocklist:
            dropped["blocklist"] += 1
        else:
            seen.add(word)
            kept.append(word)
    return kept, dropped


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--out", default="data", help="output directory (default: data)")
    parser.add_argument("--reference-size", type=int, default=50_000)
    parser.add_argument("--valid-size", type=int, default=200_000)
    parser.add_argument("--blocklist", default=str(BLOCKLIST_PATH))
    parser.add_argument("--allow-no-vowel", action="store_true", help="keep words like 'tv', 'mr'")
    args = parser.parse_args(argv)

    import wordfreq

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    blocklist_path = Path(args.blocklist)
    if not blocklist_path.exists():
        blocklist_path.write_text(BLOCKLIST_TEMPLATE, encoding="utf-8")
        print(f"created empty blocklist template: {blocklist_path}")
    blocklist = load_blocklist(blocklist_path)

    candidates = wordfreq.top_n_list("en", 1_000_000, ascii_only=True)
    kept, dropped = filter_candidates(candidates, blocklist, require_vowel=not args.allow_no_vowel)
    if len(kept) < args.valid_size:
        raise SystemExit(
            f"only {len(kept)} usable words, need {args.valid_size}: lower --valid-size"
        )

    valid = kept[: args.valid_size]
    reference = kept[: args.reference_size]
    reference_path = out / f"reference_{label(args.reference_size)}.txt"
    valid_path = out / f"valid_{label(args.valid_size)}.txt"
    reference_path.write_text("\n".join(reference) + "\n", encoding="utf-8")
    valid_path.write_text(
        "".join(f"{word}\t{wordfreq.zipf_frequency(word, 'en'):.2f}\n" for word in valid),
        encoding="utf-8",
    )

    print(f"candidates from wordfreq : {len(candidates)}")
    print(f"dropped                  : {dict(dropped)}")
    print(f"blocklist entries        : {len(blocklist)}")
    print(f"reference list           : {len(reference)} -> {reference_path}")
    print(f"valid list               : {len(valid)} -> {valid_path}")
    for position in (1, 100, 1_000, 10_000, len(reference)):
        if position <= len(reference):
            print(f"  reference word #{position:<6}: {reference[position - 1]}")


if __name__ == "__main__":
    main()
