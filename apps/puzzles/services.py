import logging
import time
from dataclasses import dataclass
from datetime import date

from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from apps.core.exceptions import DailyUnavailable
from apps.core.utils import describe_exception, utc_today
from apps.embeddings.service import embed_words
from apps.puzzles.exceptions import PuzzleActivationError
from apps.puzzles.models import DailyChallenge, PipelineStatus, StageLevel
from apps.ranking.builder import build_target_index
from apps.words.models import Word
from apps.words.normalization import normalize_and_validate

logger = logging.getLogger(__name__)

Puzzle = DailyChallenge | StageLevel
STAGE_NUMBER_LOCK = 7_040_001  # pg_advisory_xact_lock key for stage numbering


@dataclass(frozen=True)
class ActivationResult:
    ok: bool
    error: str  # empty on success
    number: int | None  # the stage number (None for daily challenges)
    index_build_ms: int | None
    total_ms: int


def stage_number_gaps() -> list[int]:
    """Numbers missing between 1 and the highest assigned stage number."""
    numbers = set(StageLevel.objects.filter(number__isnull=False).values_list("number", flat=True))
    if not numbers:
        return []
    return [n for n in range(1, max(numbers) + 1) if n not in numbers]


def approved_target_words() -> list[Word]:
    """Distinct target words of all approved puzzles (daily and stage), ordered by text."""
    ids = set(DailyChallenge.objects.filter(is_approved=True).values_list("word_id", flat=True))
    ids |= set(StageLevel.objects.filter(is_approved=True).values_list("word_id", flat=True))
    return list(Word.objects.filter(pk__in=ids).order_by("text"))


def activate_puzzle(
    puzzle: Puzzle, *, approved_by=None, context: str = "admin_save"
) -> ActivationResult:
    """Run the activation pipeline for an approved, saved puzzle (02-ARCHITECTURE section 5).

    1. validate the target word    2. make sure it has an embedding (logged)
    3. build or refresh its TargetIndex    4. stage only: assign the next number
    5. mark the puzzle ready

    Steps 3-5 share one savepoint. On any failure approval is reverted, the status becomes
    'failed' and the error text is stored; the result then has ok=False (nothing is raised).
    """
    if puzzle.pk is None:
        raise ValueError("the puzzle must be saved before it can be activated")
    if not puzzle.is_approved:
        raise ValueError("only approved puzzles can be activated")

    started = time.perf_counter()
    original_number = puzzle.number if isinstance(puzzle, StageLevel) else None
    try:
        word = Word.objects.get(pk=puzzle.word_id)
        _validate_target(word)
        embed_words([word], context)  # outside the savepoint: a failed call stays logged
        with transaction.atomic():
            index = build_target_index(word, context=context)
            _assign_number(puzzle)
            _mark_ready(puzzle, approved_by)
    except Exception as exc:
        logger.exception("puzzle activation failed (%s %s)", type(puzzle).__name__, puzzle.pk)
        message = describe_exception(exc)
        _mark_failed(puzzle, message, original_number)
        return ActivationResult(False, message, None, None, _elapsed_ms(started))
    number = puzzle.number if isinstance(puzzle, StageLevel) else None
    return ActivationResult(True, "", number, index.build_ms, _elapsed_ms(started))


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _validate_target(word: Word) -> None:
    if normalize_and_validate(word.text) != word.text:
        raise PuzzleActivationError(f"{word.text!r} is not a normalized word")
    if word.is_blocked:
        raise PuzzleActivationError(f"{word.text!r} is blocked and cannot be a puzzle target")


def _assign_number(puzzle: Puzzle) -> None:
    """Next stage number (max + 1) when the stage has none. Serialized by an advisory lock."""
    if not isinstance(puzzle, StageLevel) or puzzle.number is not None:
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [STAGE_NUMBER_LOCK])
    top = StageLevel.objects.aggregate(top=Max("number"))["top"] or 0
    puzzle.number = top + 1


def _mark_ready(puzzle: Puzzle, approved_by) -> None:
    fields = ["pipeline_status", "pipeline_error", "approved_at", "approved_by", "updated_at"]
    puzzle.pipeline_status = PipelineStatus.READY
    puzzle.pipeline_error = ""
    if puzzle.approved_at is None:  # first approval
        puzzle.approved_at = timezone.now()
        if approved_by is not None:
            puzzle.approved_by = approved_by
    if isinstance(puzzle, StageLevel):
        fields.append("number")
    puzzle.save(update_fields=fields)


def _mark_failed(puzzle: Puzzle, message: str, original_number: int | None) -> None:
    puzzle.is_approved = False
    puzzle.approved_at = None
    puzzle.approved_by = None
    puzzle.pipeline_status = PipelineStatus.FAILED
    puzzle.pipeline_error = message
    if isinstance(puzzle, StageLevel):
        puzzle.number = original_number  # in memory only: the savepoint already rolled back
    puzzle.save(
        update_fields=[
            "is_approved",
            "approved_at",
            "approved_by",
            "pipeline_status",
            "pipeline_error",
            "updated_at",
        ]
    )


def playable_dailies():
    """Daily challenges a player may be given: approved and fully built."""
    return DailyChallenge.objects.filter(is_approved=True, pipeline_status=PipelineStatus.READY)


def playable_stages():
    """Numbered stages a player may play, in order: approved and fully built."""
    return StageLevel.objects.filter(
        is_approved=True, pipeline_status=PipelineStatus.READY, number__isnull=False
    ).order_by("number")


def get_today_daily(today: date | None = None) -> tuple[DailyChallenge, bool]:
    """(challenge, is_fallback) for the UTC day (01-PRODUCT-SPEC section 3.1).

    Without a playable challenge for today, the most recent earlier one is repeated
    (is_fallback=True). Raises DailyUnavailable when there is nothing to show.
    """
    today = today or utc_today()
    exact = playable_dailies().filter(date=today).first()
    if exact is not None:
        return exact, False
    previous = playable_dailies().filter(date__lt=today).order_by("-date").first()
    if previous is not None:
        return previous, True
    raise DailyUnavailable()
