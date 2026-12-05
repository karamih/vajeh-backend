from django.contrib import admin

from apps.core.admin_utils import ReadOnlyAdminMixin
from apps.words.models import DictionaryVersion, Word, WordEmbedding


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    list_display = ("text", "length", "is_reference", "is_blocked", "source", "zipf_freq")
    list_editable = ("is_blocked",)
    list_filter = ("is_reference", "is_blocked", "source")
    search_fields = ("text",)  # ILIKE '%q%', served by the pg_trgm GIN index
    ordering = ("text",)
    list_per_page = 50
    show_full_result_count = False

    def get_readonly_fields(self, request, obj=None):
        readonly = ["length", "created_at", "updated_at"]
        if obj is not None:
            readonly.insert(0, "text")  # a word's text is its identity
        return readonly


@admin.register(WordEmbedding)
class WordEmbeddingAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("target_word", "model_key", "provider", "created_at")
    list_filter = ("model_key", "provider")
    list_select_related = ("word",)
    search_fields = ("word__text",)
    fields = ("word", "model_key", "provider", "vector_preview", "created_at", "updated_at")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).defer("vector")

    @admin.display(description="Word", ordering="word__text")
    def target_word(self, obj):
        return obj.word.text

    @admin.display(description="Vector")
    def vector_preview(self, obj):
        values = list(obj.vector)  # loads the deferred column for this single row
        head = ", ".join(f"{value:.4f}" for value in values[:5])
        return f"{len(values)} dims: [{head}, ...]"


@admin.register(DictionaryVersion)
class DictionaryVersionAdmin(admin.ModelAdmin):
    list_display = ("name", "model_key", "ref_word_count", "is_active", "imported_at")
    list_filter = ("is_active", "model_key")
    search_fields = ("name",)
    fields = (
        "name",
        "model_key",
        "ref_word_count",
        "is_active",
        "checksum",
        "source_meta",
        "imported_at",
        "notes",
        "created_at",
        "updated_at",
    )
    # Only notes are editable: versions are created and activated by management commands.
    readonly_fields = tuple(f for f in fields if f != "notes")

    def has_add_permission(self, request):
        return False
