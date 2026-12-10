from dataclasses import dataclass

from django.conf import settings
from django.db.models import Max, Min

from apps.game.access import StageAccess, stage_access
from apps.game.models import GameSession
from apps.puzzles.models import DailyChallenge, PipelineStatus
from apps.puzzles.services import playable_stages


@dataclass(frozen=True)
class StageResult:
    stars: int | None  # best stars over all won attempts
    best_guess_count: int  # fewest guesses over all won attempts


@dataclass(frozen=True)
class StageProgress:
    total: int
    completed: int
    highest_unlocked: int
    total_stars: int


def won_stage_results(player, numbers=None) -> dict[int, StageResult]:
    """{stage number: best result} for the playable stages the player has won.

    Always derived from sessions (never from the denormalized Player counters).
    """
    rows = GameSession.objects.filter(
        player=player,
        mode=GameSession.Mode.STAGE,
        status=GameSession.Status.WON,
        stage__is_approved=True,
        stage__pipeline_status=PipelineStatus.READY,
        stage__number__isnull=False,
    )
    if numbers is not None:
        rows = rows.filter(stage__number__in=list(numbers))
    rows = (
        rows.values("stage__number")
        .annotate(stars=Max("stars"), best=Min("guess_count"))
        .order_by("stage__number")
    )
    return {
        row["stage__number"]: StageResult(stars=row["stars"], best_guess_count=row["best"])
        for row in rows
    }


def stage_progress(player) -> StageProgress:
    numbers = list(playable_stages().values_list("number", flat=True))
    results = won_stage_results(player)
    if not numbers:
        return StageProgress(total=0, completed=0, highest_unlocked=0, total_stars=0)
    highest = next((n for n in numbers if n not in results), numbers[-1])
    return StageProgress(
        total=len(numbers),
        completed=len(results),
        highest_unlocked=highest,
        total_stars=sum(result.stars or 0 for result in results.values()),
    )


def stage_list_items(player, stages) -> list[dict]:
    """List rows for one window of playable stages (ordered by number)."""
    stages = list(stages)
    if not stages:
        return []
    numbers = [stage.number for stage in stages]
    previous = (
        playable_stages()
        .filter(number__lt=numbers[0])
        .order_by("-number")
        .values_list("number", flat=True)
        .first()
    )
    results = won_stage_results(player, numbers + ([previous] if previous is not None else []))
    previous_won = True if previous is None else previous in results
    limit = settings.GUEST_STAGE_LIMIT
    items = []
    for number in numbers:
        result = results.get(number)
        access = stage_access(
            won=result is not None,
            previous_won=previous_won,
            is_guest=player.is_guest,
            number=number,
            guest_limit=limit,
        )
        items.append(
            {
                "number": number,
                "state": access.state,
                "locked_reason": access.locked_reason,
                "stars": result.stars if result else None,
                "best_guess_count": result.best_guess_count if result else None,
            }
        )
        previous_won = result is not None
    return items


def daily_session_summary(player, challenge: DailyChallenge) -> dict | None:
    """The player's session on this daily challenge (never contains the word), or None."""
    session = (
        GameSession.objects.filter(player=player, daily=challenge)
        .only("id", "status", "guess_count", "best_rank", "stars")
        .first()
    )
    if session is None:
        return None
    return {
        "id": session.pk,
        "status": session.status,
        "guess_count": session.guess_count,
        "best_rank": session.best_rank,
        "stars": session.stars,
    }


def stage_access_for(player, number: int) -> StageAccess:
    """Where a single stage stands for a player (same rules as the stage list)."""
    previous = (
        playable_stages()
        .filter(number__lt=number)
        .order_by("-number")
        .values_list("number", flat=True)
        .first()
    )
    wanted = [number] if previous is None else [number, previous]
    results = won_stage_results(player, wanted)
    return stage_access(
        won=number in results,
        previous_won=previous is None or previous in results,
        is_guest=player.is_guest,
        number=number,
        guest_limit=settings.GUEST_STAGE_LIMIT,
    )
