from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.analytics.events import record_client_events
from apps.analytics.serializers import EventBatchSerializer
from apps.players.api import PlayerAPIView


class EventsView(PlayerAPIView):
    @extend_schema(
        operation_id="analytics_events", request=EventBatchSerializer, responses={204: None}
    )
    def post(self, request):
        serializer = EventBatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record_client_events(request.player, serializer.validated_data["events"])
        return Response(status=204)
