from django.contrib import admin

from apps.core.admin_utils import ReadOnlyAdminMixin
from apps.players.models import Badge, Player, PlayerBadge, PlayerMergeLog


class AccountTypeFilter(admin.SimpleListFilter):
    title = "account type"
    parameter_name = "account"

    def lookups(self, request, model_admin):
        return [("guest", "Guest"), ("registered", "Registered")]

    def queryset(self, request, queryset):
        if self.value() == "guest":
            return queryset.filter(user__isnull=True)
        if self.value() == "registered":
            return queryset.filter(user__isnull=False)
        return queryset


class PlayerBadgeInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = PlayerBadge
    extra = 0
    can_delete = False
    fields = ("badge", "earned_at", "session")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("badge", "session")


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "email",
        "guest",
        "level",
        "xp",
        "current_streak",
        "total_wins",
        "stages_completed",
        "plan",
        "last_seen_at",
    )
    list_filter = (AccountTypeFilter, "plan", "first_platform")
    list_select_related = ("user",)
    search_fields = ("display_name", "user__email")
    ordering = ("-last_seen_at",)
    inlines = [PlayerBadgeInline]
    fieldsets = (
        (
            "Identity",
            {
                "fields": (
                    "id",
                    "user",
                    "guest_token",
                    "display_name",
                    "avatar_key",
                    "merged_into",
                )
            },
        ),
        (
            "Progress",
            {
                "fields": (
                    "xp",
                    "level",
                    "current_streak",
                    "best_streak",
                    "last_daily_win_date",
                    "stages_completed",
                    "total_stars",
                )
            },
        ),
        (
            "Lifetime stats",
            {"fields": ("total_wins", "total_guesses", "total_hints", "total_play_ms")},
        ),
        ("Plan", {"fields": ("plan", "premium_until")}),
        (
            "Client",
            {
                "fields": (
                    "first_platform",
                    "locale",
                    "country_code",
                    "tz_offset_min",
                    "last_seen_at",
                )
            },
        ),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )
    # Gameplay state is derived data: only the profile and plan can be edited by hand.
    readonly_fields = (
        "id",
        "user",
        "guest_token",
        "merged_into",
        "xp",
        "level",
        "current_streak",
        "best_streak",
        "last_daily_win_date",
        "stages_completed",
        "total_stars",
        "total_wins",
        "total_guesses",
        "total_hints",
        "total_play_ms",
        "first_platform",
        "locale",
        "country_code",
        "tz_offset_min",
        "last_seen_at",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False  # players are created by the bootstrap endpoint

    @admin.display(description="Email")
    def email(self, obj):
        return obj.user.email if obj.user_id else "-"

    @admin.display(description="Guest", boolean=True)
    def guest(self, obj):
        return obj.is_guest


@admin.register(PlayerMergeLog)
class PlayerMergeLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "guest_player", "user_player")
    list_select_related = ("guest_player", "user_player")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("sort_order", "code", "name", "icon_key")
    list_display_links = ("code",)
    ordering = ("sort_order",)
    search_fields = ("code", "name")


@admin.register(PlayerBadge)
class PlayerBadgeAdmin(admin.ModelAdmin):
    list_display = ("player", "badge", "earned_at")
    list_filter = ("badge",)
    list_select_related = ("player", "badge")
    raw_id_fields = ("player", "session")
    search_fields = ("player__display_name", "badge__code")
