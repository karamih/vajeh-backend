from django.contrib import admin

from apps.core.admin_utils import ReadOnlyAdminMixin
from apps.game.models import GameSession, Guess, InvalidGuess


class GuessInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = Guess
    extra = 0
    can_delete = False
    ordering = ("index_in_session",)
    fields = (
        "index_in_session",
        "guess_word",
        "source",
        "rank",
        "proximity",
        "is_new_best",
        "is_win",
        "ms_since_start",
    )
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("word")

    @admin.display(description="Word")
    def guess_word(self, obj):
        return obj.word.text


@admin.register(GameSession)
class GameSessionAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "short_id",
        "player",
        "mode",
        "puzzle",
        "status",
        "guess_count",
        "hint_count",
        "best_rank",
        "stars",
        "was_guest",
        "started_at",
    )
    list_filter = ("mode", "status", "was_guest", "platform")
    list_select_related = ("player", "daily", "stage", "word")
    search_fields = ("player__display_name", "word__text")
    date_hierarchy = "started_at"
    ordering = ("-started_at",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [GuessInline]

    @admin.display(description="Session")
    def short_id(self, obj):
        return str(obj.id)[:8]

    @admin.display(description="Puzzle")
    def puzzle(self, obj):
        return str(obj.daily or obj.stage)


@admin.register(Guess)
class GuessAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("raw_text", "rank", "source", "is_win", "player", "session", "created_at")
    list_filter = ("source", "is_win")
    list_select_related = ("player", "session", "word")
    search_fields = ("raw_text", "word__text")
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)


@admin.register(InvalidGuess)
class InvalidGuessAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("raw_text", "normalized", "reason", "player", "created_at")
    list_filter = ("reason",)
    list_select_related = ("player",)
    search_fields = ("raw_text", "normalized")
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
