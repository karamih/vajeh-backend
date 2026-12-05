class ReadOnlyAdminMixin:
    """View-only admin: nothing can be added or edited through the UI.

    Put it BEFORE admin.ModelAdmin / admin.TabularInline in the bases. Deleting still follows
    the normal permissions (needed for pruning logs).
    """

    show_full_result_count = False  # skip the expensive COUNT(*) on big tables

    def has_add_permission(self, request, *args, **kwargs):
        return False

    def has_change_permission(self, request, *args, **kwargs):
        return False
