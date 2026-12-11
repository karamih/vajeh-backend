from django.conf import settings
from django.db.models import Count, Q

from apps.analytics.models import PuzzleStats
from apps.core.exceptions import ResourceNotFound, SessionNotFinished
from apps.core.utils import utc_today
from apps.game.constants import (
    CLOSE_GUESS_MAX_RANK,
    RESULT_CLOSEST_COUNT,
    RESULT_NEIGHBOR_COUNT,
    SHARE_SQUARES_MAX,
)
from apps.game.models import GameSession, Guess
from apps.game.progress import stage_progress
from apps.gamification.services import displayed_streak
from apps.players.models import Player
from apps.puzzles.services import playable_stages
from apps.ranking.service import neighbors_or_empty

Status = GameSession.Status

# Rank bands (05-FRONTEND-DESIGN): 1 gold, 2-10 purple, 11-100 green, 101-1000 orange, >1000 red.
_BANDS = ((1, "🟨"), (10, "🟪"), (100, "🟩"), (1000, "🟧"))
_RED = "🟥"


def rank_square(rank: int) -> str:
    for limit, square in _BANDS:
        if rank <= limit:
            return square
    return _RED


def build_result(session: GameSession, player: Player) -> dict:
    """The result payload of a finished session (04-API-SPEC "result").

    Computed from stored data only and never writes, so it can be requested any number of
    times (XP is awarded once, when the session finishes).
    """
    if session.status == Status.IN_PROGRESS:
        raise SessionNotFinished()
    if session.status not in (Status.WON, Status.GAVE_UP):
        raise ResourceNotFound()  # abandoned: a leftover of a guest merge, nothing to show

    rows = list(session.guesses.select_related("word").order_by("index_in_session"))
    guesses = [row for row in rows if row.source == Guess.Source.GUESS]
    timeline = [row.rank for row in rows if row.is_new_best]
    close = sum(1 for row in guesses if row.rank <= CLOSE_GUESS_MAX_RANK)
    closest = sorted(
        (row for row in guesses if not row.is_win),
        key=lambda row: (row.rank, row.index_in_session),
    )[:RESULT_CLOSEST_COUNT]

    return {
        "status": session.status,
        "target_word": session.word.text,
        "mode": session.mode,
        "stage_number": session.stage.number if session.stage_id else None,
        "stats": {
            "guess_count": session.guess_count,
            "hint_count": session.hint_count,
            "invalid_count": session.invalid_count,
            "duration_ms": session.duration_ms,
            "active_ms": session.active_ms,
            "close_guesses": close,
            "far_guesses": len(guesses) - close,
            "best_rank_timeline": timeline,
        },
        "closest": [{"word": row.word.text, "rank": row.rank} for row in closest],
        "neighbors": neighbors_or_empty(session.word_id, RESULT_NEIGHBOR_COUNT),
        "stars": session.stars,
        "xp_awarded": session.xp_awarded,
        "level_up": None,  # Phase 06
        "streak": {
            "current": displayed_streak(player, utc_today()),
            "best": player.best_streak,
        },
        "new_badges": [],  # Phase 06
        "global": global_comparison(session),
        "next": next_step(session, player),
        "share_text": share_text(session, timeline),
    }


def _puzzle_key(session: GameSession) -> dict:
    return {"daily_id": session.daily_id} if session.daily_id else {"stage_id": session.stage_id}


def global_comparison(session: GameSession) -> dict:
    """Averages over everyone's first attempts (PuzzleStats) and where this win ranks among
    the other players' wins: the share of them who needed MORE guesses (None until someone
    else has won the puzzle)."""
    key = _puzzle_key(session)
    avg_guesses = avg_duration_ms = percentile = None
    stats = PuzzleStats.objects.filter(**key).first()
    if stats is not None and stats.plays:
        avg_guesses = round(stats.total_guesses / stats.plays, 1)
        avg_duration_ms = round(stats.total_duration_ms / stats.plays)
    if session.status == Status.WON:
        others = GameSession.objects.filter(status=Status.WON, attempt_number=1, **key).exclude(
            player_id=session.player_id
        )
        counts = others.aggregate(
            total=Count("pk"), slower=Count("pk", filter=Q(guess_count__gt=session.guess_count))
        )
        if counts["total"]:
            percentile = round(100 * counts["slower"] / counts["total"])
    return {
        "avg_guesses": avg_guesses,
        "avg_duration_ms": avg_duration_ms,
        "percentile_guesses": percentile,
    }


def next_step(session: GameSession, player: Player) -> dict | None:
    """What the result screen offers next (None after a give-up: the player retries)."""
    if session.status != Status.WON:
        return None
    limit = settings.GUEST_STAGE_LIMIT
    if session.stage_id:
        following = (
            playable_stages()
            .filter(number__gt=session.stage.number)
            .values_list("number", flat=True)
            .first()
        )
        if following is None:
            return {"type": "daily", "stage_number": None, "requires_login": False}
        return {
            "type": "stage",
            "stage_number": following,
            "requires_login": player.is_guest and following > limit,
        }
    target = stage_progress(player).highest_unlocked
    if not target:
        return None
    return {
        "type": "stage",
        "stage_number": target,
        "requires_login": player.is_guest and target > limit,
    }


def share_text(session: GameSession, timeline: list[int]) -> str | None:
    """'Vajeh stage 4 ⭐⭐ 17 guesses' plus one colored square per step of the climb."""
    if session.status != Status.WON:
        return None
    label = (
        f"Vajeh stage {session.stage.number}"
        if session.stage_id
        else f"Vajeh #{session.daily.number}"
    )
    noun = "guess" if session.guess_count == 1 else "guesses"
    head = f"{label} {'⭐' * (session.stars or 0)} {session.guess_count} {noun}"
    squares = "".join(rank_square(rank) for rank in timeline[-SHARE_SQUARES_MAX:])
    return f"{head}\n{squares}" if squares else head
