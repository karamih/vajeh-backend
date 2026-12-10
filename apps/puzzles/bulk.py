from dataclasses import dataclass, field

from django.db import transaction

from apps.core.exceptions import InvalidWordFormat
from apps.puzzles.models import StageLevel
from apps.puzzles.services import activate_puzzle
from apps.words.normalization import normalize_and_validate
from apps.words.services import get_or_create_admin_word, is_word_blocked

REASON_INVALID = "not a valid word (2-30 letters, a-z only)"
REASON_DUPLICATE = "duplicate in this list"
REASON_BLOCKED = "blocked word"
REASON_EXISTS = "already a stage"


@dataclass
class BulkAddReport:
    created: list[tuple[str, int | None]] = field(default_factory=list)  # (word, stage number)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (word, reason)
    failed: list[tuple[str, str]] = field(default_factory=list)  # nothing was created
    activation_failed: list[tuple[str, str]] = field(default_factory=list)  # created, not approved

    @property
    def has_problems(self) -> bool:
        return bool(self.failed or self.activation_failed)

    def summary(self) -> str:
        head = f"{len(self.created)} created"
        approved = sum(1 for _, number in self.created if number is not None)
        if approved:
            head += f" ({approved} approved)"
        parts = [head]
        if self.skipped:
            parts.append(f"{len(self.skipped)} skipped")
        if self.failed:
            parts.append(f"{len(self.failed)} failed")
        if self.activation_failed:
            parts.append(f"{len(self.activation_failed)} created but not approved")
        return "Bulk add: " + ", ".join(parts) + "."


def bulk_add_stages(
    lines,
    *,
    approve: bool,
    difficulty: str = StageLevel.Difficulty.EASY,
    approved_by=None,
) -> BulkAddReport:
    """Create one stage per word, in input order (blank lines and '#' lines are ignored).

    With `approve`, each stage runs the activation pipeline right away, so numbers are
    assigned in input order and stay contiguous: a word that fails never uses up a number.
    """
    report = BulkAddReport()
    seen: set[str] = set()
    for raw in lines:
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        try:
            text = normalize_and_validate(raw)
        except InvalidWordFormat:
            report.failed.append((raw[:40], REASON_INVALID))
            continue
        if text in seen:
            report.skipped.append((text, REASON_DUPLICATE))
            continue
        seen.add(text)
        if is_word_blocked(text):
            report.failed.append((text, REASON_BLOCKED))
            continue
        if StageLevel.objects.filter(word__text=text).exists():
            report.skipped.append((text, REASON_EXISTS))
            continue

        with transaction.atomic():
            word = get_or_create_admin_word(text)
            stage = StageLevel.objects.create(word=word, difficulty_tag=difficulty)
        if not approve:
            report.created.append((text, None))
            continue
        stage.is_approved = True
        stage.save(update_fields=["is_approved", "updated_at"])
        result = activate_puzzle(stage, approved_by=approved_by)
        if result.ok:
            report.created.append((text, result.number))
        else:
            report.activation_failed.append((text, result.error))
    return report
