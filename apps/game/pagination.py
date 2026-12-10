from rest_framework import serializers

from apps.core.pagination import StandardPagination


class StagePagination(StandardPagination):
    """`?around=<number>` returns the page that contains that stage (and wins over `page`)."""

    def get_page_number(self, request, paginator):
        raw = request.query_params.get("around")
        if raw is None:
            return super().get_page_number(request, paginator)
        try:
            around = int(raw)
        except ValueError:
            around = 0
        if around < 1:
            raise serializers.ValidationError({"around": ["A positive integer is required."]})
        before = paginator.object_list.filter(number__lt=around).count()
        return min(before // paginator.per_page + 1, paginator.num_pages)
