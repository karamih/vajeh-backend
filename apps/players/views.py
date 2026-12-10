from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.players.api import PlayerAPIView
from apps.players.authentication import PlayerAuthentication
from apps.players.guest_cookie import set_guest_cookie
from apps.players.serializers import (
    BootstrapRequestSerializer,
    PlayerSerializer,
    PlayerUpdateSerializer,
)
from apps.players.services import bootstrap_player, player_data, update_profile
from apps.players.throttles import BootstrapThrottle


class BootstrapView(APIView):
    """Create a guest player (and its cookie) when the request has no identity."""

    authentication_classes = [PlayerAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle, BootstrapThrottle]

    @extend_schema(
        operation_id="players_bootstrap",
        request=BootstrapRequestSerializer,
        responses=PlayerSerializer,
    )
    def post(self, request):
        serializer = BootstrapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        player = bootstrap_player(getattr(request, "player", None), **serializer.validated_data)
        response = Response(PlayerSerializer(player_data(player)).data)
        if player.is_guest:
            set_guest_cookie(response, player.guest_token)  # also renews the cookie
        return response


class MeView(PlayerAPIView):
    @extend_schema(operation_id="players_me_retrieve", responses=PlayerSerializer)
    def get(self, request):
        return Response(PlayerSerializer(player_data(request.player)).data)

    @extend_schema(
        operation_id="players_me_update",
        request=PlayerUpdateSerializer,
        responses=PlayerSerializer,
    )
    def patch(self, request):
        serializer = PlayerUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        player = update_profile(request.player, **serializer.validated_data)
        return Response(PlayerSerializer(player_data(player)).data)
