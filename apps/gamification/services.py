import math
from dataclasses import dataclass
from datetime import date, timedelta


def xp_for_level(level: int) -> int:
    """Cumulative XP needed to reach `level`: 50 * L * (L - 1) (L1 = 0, L2 = 100, L3 = 300...)."""
    return 50 * level * (level - 1)


def xp_to_level(xp: int) -> int:
    """floor((1 + sqrt(1 + xp / 12.5)) / 2), in exact integer arithmetic."""
    xp = max(0, int(xp))
    return (5 + math.isqrt(25 + 2 * xp)) // 10


@dataclass(frozen=True)
class XpProgress:
    level: int
    xp_into_level: int
    xp_for_next_level: int  # size of the current level: XP needed to reach the next one


def xp_progress(xp: int) -> XpProgress:
    xp = max(0, int(xp))
    level = xp_to_level(xp)
    floor = xp_for_level(level)
    return XpProgress(
        level=level,
        xp_into_level=xp - floor,
        xp_for_next_level=xp_for_level(level + 1) - floor,
    )


def displayed_streak(player, today: date) -> int:
    """The daily streak to show: 0 once the last daily win is older than yesterday."""
    last = player.last_daily_win_date
    if last is None or last < today - timedelta(days=1):
        return 0
    return player.current_streak


@dataclass(frozen=True)
class CompletionRewards:
    """What finishing a session earned. Phase 06 extends this (level-up, streak, badges)."""

    xp_awarded: int = 0
    is_first_win: bool = False


def award_completion(session) -> CompletionRewards:
    """Rewards for a won session. Phase 05 stub: awards nothing; Phase 06 implements it."""
    return CompletionRewards()
