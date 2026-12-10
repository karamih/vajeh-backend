from rest_framework.permissions import BasePermission

from apps.core.exceptions import PlayerRequired


class HasPlayer(BasePermission):
    """The request must carry a player identity; otherwise 401 `player_required`."""

    def has_permission(self, request, view) -> bool:
        if getattr(request, "player", None) is None:
            raise PlayerRequired()
        return True
