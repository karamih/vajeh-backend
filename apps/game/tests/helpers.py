from dataclasses import dataclass
from datetime import date

from apps.game.models import GameSession
from apps.puzzles.models import DailyChallenge, PipelineStatus, StageLevel
from apps.puzzles.tests.helpers import make_playable_daily
from apps.ranking.builder import build_target_index
from apps.ranking.tests.helpers import ReferenceSet, make_reference_set


def add_sessions(
    player,
    stages,
    *,
    status: str = GameSession.Status.WON,
    stars: int | None = 3,
    guess_count: int = 10,
    attempt_number: int = 1,
) -> list[GameSession]:
    """One stage session per stage for `player`, in one query."""
    won = status == GameSession.Status.WON
    return GameSession.objects.bulk_create(
        [
            GameSession(
                player=player,
                mode=GameSession.Mode.STAGE,
                stage=stage,
                word_id=stage.word_id,
                status=status,
                stars=stars if won else None,
                guess_count=guess_count,
                attempt_number=attempt_number,
                was_guest=player.is_guest,
            )
            for stage in stages
        ]
    )


@dataclass
class World:
    """A playable game: a reference dictionary and stages whose targets have indexes."""

    ref: ReferenceSet
    stages: list[StageLevel]


def build_world(stage_count: int = 5, ref_size: int = 40) -> World:
    """Reference set plus approved, built stages 1..stage_count. Stage k's target is ref word
    k-1 (words sit on a line, so ranks are known: word j has rank j + 1 for target 0)."""
    ref = make_reference_set(ref_size)
    stages = []
    for number, word in enumerate(ref.words[:stage_count], start=1):
        stages.append(
            StageLevel.objects.create(
                word=word, number=number, is_approved=True, pipeline_status=PipelineStatus.READY
            )
        )
        build_target_index(word)
    return World(ref=ref, stages=stages)


def add_daily(world: World, day: date, k: int = 10) -> DailyChallenge:
    """An approved, built daily challenge whose target is reference word k."""
    word = world.ref.words[k]
    challenge = make_playable_daily(day, word=word)
    build_target_index(word)
    return challenge


def json_strings(value) -> set[str]:
    """Every key and string value of a JSON payload, as a set of whole strings (so a target
    word is never 'found' inside another word or key)."""
    found: set[str] = set()
    if isinstance(value, str):
        found.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            found.add(key)
            found |= json_strings(item)
    elif isinstance(value, list):
        for item in value:
            found |= json_strings(item)
    return found
