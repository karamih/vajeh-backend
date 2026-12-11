from django.contrib.auth import logout
from django.http import HttpResponseRedirect
from django.urls import reverse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.oauth import (
    SESSION_NEXT_KEY,
    enabled_provider_ids,
    provider_display_name,
    provider_start_path,
    sanitize_next,
)
from apps.accounts.serializers import ProviderSerializer
from apps.accounts.throttles import AuthStartThrottle
from apps.core.exceptions import ResourceNotFound
from apps.players.authentication import PlayerAuthentication


class ProvidersView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(operation_id="auth_providers", responses={200: ProviderSerializer(many=True)})
    def get(self, request):
        body = [
            {
                "id": provider,
                "name": provider_display_name(provider),
                "start_url": provider_start_path(provider),
            }
            for provider in enabled_provider_ids()
        ]
        return Response(ProviderSerializer(body, many=True).data)


class OAuthStartView(APIView):
    """Begin a sign-in: remember where to return to, then hand over to allauth (which redirects
    to the provider). Only configured providers exist."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle, AuthStartThrottle]

    @extend_schema(
        operation_id="auth_oauth_start",
        parameters=[
            OpenApiParameter(
                "next",
                str,
                OpenApiParameter.QUERY,
                required=False,
                description="Same-site path to open after signing in (default /play).",
            )
        ],
        responses={302: None},
    )
    def get(self, request, provider):
        if provider not in enabled_provider_ids():
            raise ResourceNotFound()
        request.session[SESSION_NEXT_KEY] = sanitize_next(request.query_params.get("next"))
        return HttpResponseRedirect(f"{reverse(f'{provider}_login')}?process=login")


class LogoutView(APIView):
    """End the session. Idempotent: with no session it is a no-op. CSRF is always enforced."""

    authentication_classes = [PlayerAuthentication]
    permission_classes = [AllowAny]

    @extend_schema(operation_id="auth_logout", request=None, responses={204: None})
    def post(self, request):
        logout(request._request)
        return Response(status=204)
