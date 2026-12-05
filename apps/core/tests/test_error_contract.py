import json
import re

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import DomainError, WordNotFound

factory = APIRequestFactory()


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


def make_view(exc):
    class RaisingView(APIView):
        authentication_classes = []
        permission_classes = []

        def get(self, request):
            raise exc

    return RaisingView


def call(view_cls, method="get"):
    response = view_cls.as_view()(getattr(factory, method)("/x/"))
    response.render()
    return response, json.loads(response.content)


def test_unknown_api_path_is_json_404(client):
    response = client.get("/api/v1/nope/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_validation_error_shape():
    response, body = call(make_view(exceptions.ValidationError({"word": ["required"]})))
    assert response.status_code == 400
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"] == {"word": ["required"]}


def test_django_http404_maps_to_not_found():
    response, body = call(make_view(Http404()))
    assert response.status_code == 404
    assert body["error"]["code"] == "not_found"


def test_django_permission_denied_maps_to_403():
    response, body = call(make_view(DjangoPermissionDenied()))
    assert response.status_code == 403
    assert body["error"]["code"] == "permission_denied"


def test_not_authenticated_maps_to_401_player_required():
    response, body = call(make_view(exceptions.NotAuthenticated()))
    assert response.status_code == 401
    assert body["error"]["code"] == "player_required"


def test_domain_error_shape():
    response, body = call(make_view(WordNotFound(details={"word": "xyz"})))
    assert response.status_code == 422
    assert body == {
        "error": {
            "code": "word_not_found",
            "message": "Word not found",
            "details": {"word": "xyz"},
        }
    }


def test_method_not_allowed_shape():
    response, body = call(make_view(RuntimeError("unused")), method="post")
    assert response.status_code == 405
    assert body["error"]["code"] == "method_not_allowed"


class OncePerMinute(SimpleRateThrottle):
    scope = "test_once"
    rate = "1/min"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class ThrottledView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [OncePerMinute]

    def get(self, request):
        return Response({"ok": True})


def test_throttled_returns_429_rate_limited_with_retry_after():
    first, _ = call(ThrottledView)
    assert first.status_code == 200
    second, body = call(ThrottledView)
    assert second.status_code == 429
    assert body["error"]["code"] == "rate_limited"
    assert body["error"]["details"]["retry_after"] > 0


def test_domain_error_codes_are_unique_snake_case():
    codes = [cls.code for cls in DomainError.__subclasses__()]
    assert len(codes) == len(set(codes))
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*", code) for code in codes)
