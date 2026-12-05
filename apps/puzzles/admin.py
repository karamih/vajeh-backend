from django.contrib import admin, messages

from apps.puzzles.forms import PuzzleAdminForm
from apps.puzzles.models import DailyChallenge, StageLevel
from apps.puzzles.services import stage_number_gaps
from apps.words.services import get_or_create_admin_word

PIPELINE_READONLY = (
    "pipeline_status",
    "pipeline_error",
    "approved_at",
    "approved_by",
    "created_at",
    "updated_at",
)


class PuzzleAdminMixin:
    form = PuzzleAdminForm
    list_select_related = ("word",)
    readonly_fields = PIPELINE_READONLY

    @admin.display(description="Word", ordering="word__text")
    def target_word(self, obj):
        return obj.word.text

    def save_model(self, request, obj, form, change):
        # Runs inside the admin's transaction: a failure rolls the new Word back too.
        obj.word = get_or_create_admin_word(form.cleaned_data["word_text"])
        super().save_model(request, obj, form, change)


@admin.register(DailyChallenge)
class DailyChallengeAdmin(PuzzleAdminMixin, admin.ModelAdmin):
    list_display = ("date", "puzzle_number", "target_word", "is_approved", "pipeline_status")
    list_filter = ("is_approved", "pipeline_status")
    search_fields = ("word__text", "notes")
    fields = ("date", "word_text", "is_approved", "notes", *PIPELINE_READONLY)

    @admin.display(description="#", ordering="date")
    def puzzle_number(self, obj):
        return obj.number


@admin.register(StageLevel)
class StageLevelAdmin(PuzzleAdminMixin, admin.ModelAdmin):
    list_display = (
        "target_word",
        "number",
        "difficulty_tag",
        "is_approved",
        "pipeline_status",
    )
    list_filter = ("is_approved", "pipeline_status", "difficulty_tag")
    search_fields = ("word__text", "notes")
    ordering = ("number",)
    fields = (
        "number",
        "word_text",
        "difficulty_tag",
        "is_approved",
        "notes",
        *PIPELINE_READONLY,
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        gaps = stage_number_gaps()
        if gaps:
            shown = ", ".join(str(n) for n in gaps[:10])
            more = " ..." if len(gaps) > 10 else ""
            self.message_user(
                request,
                f"Stage numbers are not contiguous. Missing: {shown}{more}",
                messages.WARNING,
            )
