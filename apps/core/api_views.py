from django.conf import settings
from django.middleware.csrf import get_token
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import ConfigSerializer, HealthSerializer
from apps.core.services import database_ok, enabled_oauth_provider_ids, get_active_dictionary
from apps.game.constants import STAR_RULES


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes: list = []
    throttle_classes: list = []  # uptime probes must never be rate limited

    @extend_schema(
        operation_id="health",
        responses={200: HealthSerializer, 503: HealthSerializer},
    )
    def get(self, request):
        db_ok = database_ok()
        dictionary = get_active_dictionary() if db_ok else None
        body = {
            "status": "ok" if db_ok else "error",
            "db": db_ok,
            "embedder": settings.EMBEDDING_MODEL_KEY,
            "dictionary": dictionary.name if dictionary else None,
        }
        return Response(HealthSerializer(body).data, status=200 if db_ok else 503)


class ConfigView(APIView):
    authentication_classes: list = []
    permission_classes: list = []

    @extend_schema(operation_id="config", responses={200: ConfigSerializer})
    def get(self, request):
        dictionary = get_active_dictionary()
        body = {
            "guest_stage_limit": settings.GUEST_STAGE_LIMIT,
            "ads_enabled": settings.ADS_ENABLED,
            "oauth_providers": enabled_oauth_provider_ids(),
            "ref_word_count": dictionary.ref_word_count if dictionary else 0,
            "daily_epoch": settings.DAILY_EPOCH_DATE,
            "star_rules": STAR_RULES,
        }
        return Response(ConfigSerializer(body).data)


class CsrfView(APIView):
    authentication_classes: list = []
    permission_classes: list = []

    @extend_schema(operation_id="auth_csrf", responses={204: None})
    def get(self, request):
        # Marks the cookie for update; CsrfViewMiddleware sets `csrftoken` on the response.
        get_token(request._request)
        return Response(status=204)
