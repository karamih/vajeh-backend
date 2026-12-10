import pytest

from apps.game.access import (
    REASON_LOGIN,
    REASON_PREVIOUS,
    STATE_COMPLETED,
    STATE_LOCKED,
    STATE_UNLOCKED,
    stage_access,
)


@pytest.mark.parametrize(
    ("won", "previous_won", "is_guest", "number", "state", "reason"),
    [
        (True, False, True, 9, STATE_COMPLETED, None),  # a won stage is always completed
        (True, True, False, 1, STATE_COMPLETED, None),
        (False, True, False, 1, STATE_UNLOCKED, None),
        (False, False, False, 2, STATE_LOCKED, REASON_PREVIOUS),
        (False, True, True, 1, STATE_UNLOCKED, None),
        (False, True, True, 3, STATE_UNLOCKED, None),  # exactly at the guest limit
        (False, True, True, 4, STATE_LOCKED, REASON_LOGIN),  # just above it
        (False, False, True, 4, STATE_LOCKED, REASON_LOGIN),  # login wins over previous_stage
        (False, False, True, 3, STATE_LOCKED, REASON_PREVIOUS),
        (False, True, False, 50, STATE_UNLOCKED, None),  # members have no cap
    ],
)
def test_stage_access_rules(won, previous_won, is_guest, number, state, reason):
    result = stage_access(
        won=won, previous_won=previous_won, is_guest=is_guest, number=number, guest_limit=3
    )
    assert (result.state, result.locked_reason) == (state, reason)
