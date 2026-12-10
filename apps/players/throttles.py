from rest_framework.throttling import SimpleRateThrottle


class BootstrapThrottle(SimpleRateThrottle):
    """20 new guests per hour per IP. Calls that already have an identity are never counted,
    because the frontend calls bootstrap on every app load."""

    scope = "bootstrap"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}

    def allow_request(self, request, view) -> bool:
        if getattr(request, "player", None) is not None:
            return True
        return super().allow_request(request, view)
