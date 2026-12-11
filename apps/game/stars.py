from apps.game.constants import (
    STAR_THREE_MAX_GUESSES,
    STAR_THREE_MAX_HINTS,
    STAR_TWO_MAX_GUESSES,
    STAR_TWO_MAX_HINTS,
)


def calculate_stars(guess_count: int, hint_count: int) -> int:
    """3 stars: no hints and <= 25 guesses; 2 stars: <= 2 hints and <= 60 guesses; else 1.

    The winning guess counts as a guess; hints never do (D-020).
    """
    if hint_count <= STAR_THREE_MAX_HINTS and guess_count <= STAR_THREE_MAX_GUESSES:
        return 3
    if hint_count <= STAR_TWO_MAX_HINTS and guess_count <= STAR_TWO_MAX_GUESSES:
        return 2
    return 1
