import math
from datetime import date, timedelta

import pytest

from apps.gamification.services import displayed_streak, xp_for_level, xp_progress, xp_to_level
from apps.players.models import Player

TODAY = date(2026, 12, 5)


@pytest.mark.parametrize(
    ("xp", "level"),
    [(0, 1), (99, 1), (100, 2), (299, 2), (300, 3), (599, 3), (600, 4), (999, 4), (1000, 5)],
)
def test_xp_to_level_table(xp, level):
    assert xp_to_level(xp) == level


def test_cumulative_xp_per_level():
    assert [xp_for_level(level) for level in (1, 2, 3, 4, 5)] == [0, 100, 300, 600, 1000]


def test_level_boundaries_are_exact():
    for level in range(1, 500):
        assert xp_to_level(xp_for_level(level)) == level
        if level > 1:
            assert xp_to_level(xp_for_level(level) - 1) == level - 1


def test_matches_the_documented_formula():
    for xp in range(0, 20_000, 7):
        assert xp_to_level(xp) == math.floor((1 + math.sqrt(1 + xp / 12.5)) / 2)


def test_negative_xp_counts_as_zero():
    assert xp_to_level(-5) == 1
    assert xp_progress(-5).xp_into_level == 0


@pytest.mark.parametrize(
    ("xp", "expected"),
    [(0, (1, 0, 100)), (100, (2, 0, 200)), (150, (2, 50, 200)), (599, (3, 299, 300))],
)
def test_xp_progress(xp, expected):
    progress = xp_progress(xp)
    assert (progress.level, progress.xp_into_level, progress.xp_for_next_level) == expected


@pytest.mark.parametrize(
    ("last_win", "expected"),
    [
        (None, 0),
        (TODAY, 3),
        (TODAY - timedelta(days=1), 3),  # yesterday: still alive
        (TODAY - timedelta(days=2), 0),  # missed a day
        (TODAY - timedelta(days=30), 0),
    ],
)
def test_displayed_streak(last_win, expected):
    player = Player(current_streak=3, last_daily_win_date=last_win)
    assert displayed_streak(player, TODAY) == expected
