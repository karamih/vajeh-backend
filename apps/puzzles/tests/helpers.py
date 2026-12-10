from apps.puzzles.models import PipelineStatus, StageLevel
from apps.puzzles.tests.factories import DailyChallengeFactory
from apps.words.models import Word
from apps.words.tests.factories import alpha


def make_playable_stages(count: int, *, start: int = 1, prefix: str = "stg") -> list[StageLevel]:
    """`count` approved, built stages numbered start..start+count-1 (use another prefix when
    calling twice in one test, so the generated words stay unique)."""
    words = Word.objects.bulk_create(
        [
            Word(text=f"{prefix}{alpha(i)}", source=Word.Source.ADMIN)
            for i in range(start, start + count)
        ]
    )
    return StageLevel.objects.bulk_create(
        [
            StageLevel(
                word=word, number=number, is_approved=True, pipeline_status=PipelineStatus.READY
            )
            for number, word in enumerate(words, start=start)
        ]
    )


def make_playable_daily(day, **kwargs):
    """An approved, built daily challenge for `day`."""
    return DailyChallengeFactory(
        date=day, is_approved=True, pipeline_status=PipelineStatus.READY, **kwargs
    )
