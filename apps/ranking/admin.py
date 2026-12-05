from django.contrib import admin

from apps.core.admin_utils import ReadOnlyAdminMixin
from apps.ranking.models import TargetIndex


@admin.register(TargetIndex)
class TargetIndexAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "target_word",
        "dictionary_version",
        "ref_count",
        "stale",
        "built_at",
        "build_ms",
    )
    list_filter = ("dictionary_version", "model_key")
    search_fields = ("word__text",)
    fields = (
        "word",
        "dictionary_version",
        "model_key",
        "ref_count",
        "stale",
        "built_at",
        "build_ms",
        "created_at",
        "updated_at",
    )
    readonly_fields = fields

    def get_queryset(self, request):
        # word_ids / sims are ~200 KB each: never load them for admin pages.
        return (
            super()
            .get_queryset(request)
            .select_related("word", "dictionary_version")
            .defer("word_ids", "sims")
        )

    @admin.display(description="Word", ordering="word__text")
    def target_word(self, obj):
        return obj.word.text

    @admin.display(description="Stale", boolean=True)
    def stale(self, obj):
        return obj.is_stale
