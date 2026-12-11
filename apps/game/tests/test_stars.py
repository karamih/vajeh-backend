import pytest

from apps.game.stars import calculate_stars


@pytest.mark.parametrize(
    ("guesses", "hints", "stars"),
    [
        (1, 0, 3),
        (25, 0, 3),  # the thresholds are inclusive
        (26, 0, 2),
        (25, 1, 2),
        (10, 2, 2),
        (60, 2, 2),
        (61, 2, 1),
        (60, 3, 1),
        (10, 3, 1),
        (500, 9, 1),
    ],
)
def test_star_rules(guesses, hints, stars):
    assert calculate_stars(guesses, hints) == stars
