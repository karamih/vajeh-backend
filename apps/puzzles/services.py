from apps.puzzles.models import StageLevel


def stage_number_gaps() -> list[int]:
    """Numbers missing between 1 and the highest assigned stage number."""
    numbers = set(StageLevel.objects.filter(number__isnull=False).values_list("number", flat=True))
    if not numbers:
        return []
    return [n for n in range(1, max(numbers) + 1) if n not in numbers]
