from rest_framework.throttling import SimpleRateThrottle


class PlayerRateThrottle(SimpleRateThrottle):
    """Rate limit per player (per IP when there is no player yet). Subclasses set `scope`."""

    def get_cache_key(self, request, view):
        player = getattr(request, "player", None)
        ident = f"player:{player.pk}" if player is not None else f"ip:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}
