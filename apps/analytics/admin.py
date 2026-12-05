from django.contrib import admin

from apps.analytics.models import AnalyticsEvent, PuzzleStats, WordStats
from apps.core.admin_utils import ReadOnlyAdminMixin


@admin.register(AnalyticsEvent)
class AnalyticsEventAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "name", "platform", "player")
    list_filter = ("name", "platform")
    list_select_related = ("player",)
    search_fields = ("name",)
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)


@admin.register(WordStats)
class WordStatsAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "target_word",
        "guess_count",
        "unique_players",
        "as_target_plays",
        "as_target_wins",
        "last_guessed_at",
    )
    list_select_related = ("word",)
    search_fields = ("word__text",)
    ordering = ("-guess_count",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Word", ordering="word__text")
    def target_word(self, obj):
        return obj.word.text


@admin.register(PuzzleStats)
class PuzzleStatsAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "mode",
        "puzzle",
        "plays",
        "wins",
        "give_ups",
        "total_guesses",
        "total_hints",
    )
    list_filter = ("mode",)
    list_select_related = ("daily", "stage")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Puzzle")
    def puzzle(self, obj):
        return str(obj.daily or obj.stage)
