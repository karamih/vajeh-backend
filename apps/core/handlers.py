from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

from apps.core.exceptions import DomainError


def error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": str(message), "details": details or {}}}


def api_exception_handler(exc, context):
    """Every API error becomes {"error": {"code", "message", "details"}}."""
    if isinstance(exc, DomainError):
        set_rollback()
        return Response(error_body(exc.code, exc.message, exc.details), status=exc.http_status)

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unhandled -> 500 (JSON via core.views.server_error)

    details: dict = {}
    if isinstance(exc, exceptions.ValidationError):
        code, message = "validation_error", "Invalid request"
        data = response.data
        details = data if isinstance(data, dict) else {"non_field_errors": data}
    elif isinstance(exc, exceptions.ParseError):
        code, message = "validation_error", "Malformed request body"
    elif isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        code, message = "player_required", "Player identity required"
        response.status_code = 401
    elif isinstance(exc, exceptions.PermissionDenied):
        code, message = "permission_denied", "You do not have permission to do that"
    elif isinstance(exc, exceptions.NotFound):
        code, message = "not_found", "Not found"
    elif isinstance(exc, exceptions.Throttled):
        code, message = "rate_limited", "Too many requests"
        details = {"retry_after": int(exc.wait) if exc.wait is not None else None}
    elif isinstance(exc, exceptions.MethodNotAllowed):
        code, message = "method_not_allowed", "Method not allowed"
    elif isinstance(exc, exceptions.UnsupportedMediaType):
        code, message = "unsupported_media_type", "Unsupported media type"
    else:
        code = getattr(exc, "default_code", "error")
        message = str(getattr(exc, "detail", "Request failed"))

    response.data = error_body(code, message, details)
    return response
