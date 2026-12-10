from dataclasses import dataclass

STATE_COMPLETED = "completed"
STATE_UNLOCKED = "unlocked"
STATE_LOCKED = "locked"
REASON_PREVIOUS = "previous_stage"
REASON_LOGIN = "login_required"


@dataclass(frozen=True)
class StageAccess:
    state: str  # completed | unlocked | locked
    locked_reason: str | None  # previous_stage | login_required | None


def stage_access(
    *, won: bool, previous_won: bool, is_guest: bool, number: int, guest_limit: int
) -> StageAccess:
    """Where a stage stands for a player (01-PRODUCT-SPEC section 3.2).

    - a stage the player already won is always `completed` (replays stay possible)
    - a guest above the stage limit is `locked` for `login_required`, even if the previous
      stage is not won either: signing in is the actionable step
    - otherwise a stage is unlocked when the previous playable stage is won
    """
    if won:
        return StageAccess(STATE_COMPLETED, None)
    if is_guest and number > guest_limit:
        return StageAccess(STATE_LOCKED, REASON_LOGIN)
    if previous_won:
        return StageAccess(STATE_UNLOCKED, None)
    return StageAccess(STATE_LOCKED, REASON_PREVIOUS)
