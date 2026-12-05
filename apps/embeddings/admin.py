from django.contrib import admin

from apps.core.admin_utils import ReadOnlyAdminMixin
from apps.embeddings.models import EmbeddingCallLog


@admin.register(EmbeddingCallLog)
class EmbeddingCallLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "provider",
        "model_key",
        "batch_size",
        "latency_ms",
        "success",
        "context",
    )
    list_filter = ("success", "context", "provider", "model_key")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
