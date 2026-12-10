from django.contrib.auth.models import AnonymousUser
from rest_framework.authentication import BaseAuthentication, SessionAuthentication

from apps.players.guest_cookie import read_guest_token
from apps.players.models import Player
from apps.players.services import get_or_create_user_player, touch_player


class PlayerAuthentication(BaseAuthentication):
    """Resolve the gameplay identity of a request (02-ARCHITECTURE section 6).

    Order: logged-in user (session cookie) -> their Player; else the signed `vajeh_guest`
    cookie -> guest Player; else no identity. On success `request.player` is the Player and
    `request.auth` too. CSRF is enforced for every unsafe method, even before an identity
    exists (DRF views are CSRF-exempt by default).
    """

    def authenticate(self, request):
        SessionAuthentication().enforce_csrf(request)
        django_request = request._request
        user = getattr(django_request, "user", None)
        if user is not None and user.is_authenticated and user.is_active:
            player = get_or_create_user_player(user)
        else:
            user = AnonymousUser()
            player = self._guest_player(django_request)
            if player is None:
                return None
        touch_player(player)
        django_request.player = player
        return user, player

    @staticmethod
    def _guest_player(django_request) -> Player | None:
        token = read_guest_token(django_request)
        if token is None:
            return None
        return Player.objects.filter(guest_token=token, user__isnull=True).first()
