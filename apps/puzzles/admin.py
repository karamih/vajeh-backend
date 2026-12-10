from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse

from apps.puzzles.bulk import bulk_add_stages
from apps.puzzles.forms import BulkStageForm, PuzzleAdminForm
from apps.puzzles.models import DailyChallenge, StageLevel
from apps.puzzles.services import activate_puzzle, stage_number_gaps
from apps.ranking.preview import neighbor_preview
from apps.words.services import get_or_create_admin_word

NEIGHBOR_PREVIEW_SIZE = 30
MAX_ERROR_LINES = 5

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
    change_form_template = "admin/puzzles/puzzle_change_form.html"
    actions = ["approve_selected", "rerun_pipeline"]

    @admin.display(description="Word", ordering="word__text")
    def target_word(self, obj):
        return obj.word.text

    @admin.display(description="Error")
    def error_summary(self, obj):
        text = obj.pipeline_error
        return text if len(text) <= 60 else text[:57] + "..."

    # --- saving -----------------------------------------------------------------

    def save_model(self, request, obj, form, change):
        # Runs inside the admin's transaction: a failure rolls the new Word back too.
        word = get_or_create_admin_word(form.cleaned_data["word_text"])
        word_changed = change and obj.word_id != word.pk
        obj.word = word
        super().save_model(request, obj, form, change)
        if obj.is_approved and (
            not change
            or word_changed
            or "is_approved" in form.changed_data
            or getattr(obj, "number", 0) is None  # an approved stage must have a number
        ):
            self._activate(request, obj)

    def _activate(self, request, obj) -> None:
        result = activate_puzzle(obj, approved_by=request.user)
        word = obj.word.text
        if result.ok:
            where = f" as stage {result.number}" if result.number else ""
            self.message_user(
                request,
                f"'{word}' activated{where} (index built in {result.index_build_ms} ms).",
                messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                f"Activation failed for '{word}' and approval was reverted: {result.error}",
                messages.ERROR,
            )

    # --- actions ----------------------------------------------------------------

    def _batch(self, request, queryset):
        limit = settings.ADMIN_BULK_LIMIT
        puzzles = list(queryset.select_related("word").order_by("pk")[: limit + 1])
        if len(puzzles) > limit:
            self.message_user(
                request,
                f"Select at most {limit} puzzles at a time (each activation takes about a second).",
                messages.ERROR,
            )
            return None
        return puzzles

    def _report_batch(self, request, done_label, done, skipped, skip_reason, failed) -> None:
        parts = [f"{done} {done_label}"]
        if skipped:
            parts.append(f"{skipped} skipped ({skip_reason})")
        if failed:
            parts.append(f"{len(failed)} failed")
        level = messages.WARNING if failed or (skipped and not done) else messages.SUCCESS
        self.message_user(request, "Pipeline: " + ", ".join(parts) + ".", level)
        for line in failed[:MAX_ERROR_LINES]:
            self.message_user(request, line, messages.ERROR)
        if len(failed) > MAX_ERROR_LINES:
            extra = len(failed) - MAX_ERROR_LINES
            self.message_user(request, f"... and {extra} more failures.", messages.ERROR)

    @admin.action(
        description="Approve selected (runs the activation pipeline)", permissions=["change"]
    )
    def approve_selected(self, request, queryset):
        puzzles = self._batch(request, queryset)
        if puzzles is None:
            return
        done = skipped = 0
        failed: list[str] = []
        for puzzle in puzzles:
            if puzzle.is_approved:
                skipped += 1
                continue
            puzzle.is_approved = True
            puzzle.save(update_fields=["is_approved", "updated_at"])
            result = activate_puzzle(puzzle, approved_by=request.user)
            if result.ok:
                done += 1
            else:
                failed.append(f"{puzzle.word.text}: {result.error}")
        self._report_batch(request, "approved", done, skipped, "already approved", failed)

    @admin.action(description="Re-run pipeline (rebuild the index)", permissions=["change"])
    def rerun_pipeline(self, request, queryset):
        puzzles = self._batch(request, queryset)
        if puzzles is None:
            return
        done = skipped = 0
        failed: list[str] = []
        for puzzle in puzzles:
            if not puzzle.is_approved:
                skipped += 1
                continue
            result = activate_puzzle(puzzle, approved_by=request.user)
            if result.ok:
                done += 1
            else:
                failed.append(f"{puzzle.word.text}: {result.error}")
        self._report_batch(request, "re-run", done, skipped, "not approved", failed)

    # --- neighbor preview -------------------------------------------------------

    def get_urls(self):
        info = self.opts.app_label, self.opts.model_name
        custom = [
            path(
                "neighbors/",
                self.admin_site.admin_view(self.neighbors_view),
                name="%s_%s_neighbors" % info,
            )
        ]
        return custom + super().get_urls()

    def neighbors_view(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        preview = neighbor_preview(request.GET.get("word", ""), n=NEIGHBOR_PREVIEW_SIZE)
        return JsonResponse(preview.as_dict())

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context["neighbors_url"] = reverse(
            f"admin:{self.opts.app_label}_{self.opts.model_name}_neighbors"
        )
        return super().render_change_form(request, context, add, change, form_url, obj)


@admin.register(DailyChallenge)
class DailyChallengeAdmin(PuzzleAdminMixin, admin.ModelAdmin):
    list_display = (
        "date",
        "puzzle_number",
        "target_word",
        "is_approved",
        "pipeline_status",
        "error_summary",
    )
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
        "error_summary",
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
        gaps = stage_number_gaps()  # after activation, so a freshly assigned number counts
        if gaps:
            shown = ", ".join(str(n) for n in gaps[:10])
            more = " ..." if len(gaps) > 10 else ""
            self.message_user(
                request,
                f"Stage numbers are not contiguous. Missing: {shown}{more}",
                messages.WARNING,
            )

    def get_urls(self):
        custom = [
            path(
                "bulk-add/",
                self.admin_site.admin_view(self.bulk_add_view),
                name="puzzles_stagelevel_bulk_add",
            )
        ]
        return custom + super().get_urls()

    def bulk_add_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        form = BulkStageForm()
        report = None
        if request.method == "POST":
            form = BulkStageForm(request.POST)
            if form.is_valid():
                data = form.cleaned_data
                report = bulk_add_stages(
                    data["words"],
                    approve=data["approve"],
                    difficulty=data["difficulty"],
                    approved_by=request.user,
                )
                retry = "\n".join(word for word, _ in report.failed)  # fix and resubmit
                form = BulkStageForm(
                    initial={
                        "words": retry,
                        "difficulty": data["difficulty"],
                        "approve": data["approve"],
                    }
                )
                level = messages.WARNING if report.has_problems else messages.SUCCESS
                self.message_user(request, report.summary(), level)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.opts,
            "title": "Bulk add stages",
            "form": form,
            "report": report,
            "limit": settings.ADMIN_BULK_LIMIT,
        }
        return TemplateResponse(request, "admin/puzzles/stagelevel/bulk_add.html", context)
