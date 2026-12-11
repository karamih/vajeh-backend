from rest_framework.throttling import SimpleRateThrottle


class AuthStartThrottle(SimpleRateThrottle):
    """20 sign-in starts per hour per IP."""

    scope = "auth_start"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
