from rest_framework.views import APIView

from apps.players.authentication import PlayerAuthentication
from apps.players.permissions import HasPlayer


class PlayerAPIView(APIView):
    """Base class for endpoints that need a player (guest or logged in): `request.player`."""

    authentication_classes = [PlayerAuthentication]
    permission_classes = [HasPlayer]
