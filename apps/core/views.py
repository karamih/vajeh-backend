from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.defaults import server_error as django_server_error

from apps.core.handlers import error_body


@csrf_exempt
def api_not_found(request, *args, **kwargs):
    return JsonResponse(error_body("not_found", "Not found"), status=404)


def server_error(request, *args, **kwargs):
    if request.path.startswith("/api/"):
        return JsonResponse(error_body("server_error", "Something went wrong"), status=500)
    return django_server_error(request)
