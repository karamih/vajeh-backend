from django.conf import settings
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core import api_views

urlpatterns = [
    path("health/", api_views.HealthView.as_view(), name="health"),
    path("config/", api_views.ConfigView.as_view(), name="config"),
    path("auth/csrf/", api_views.CsrfView.as_view(), name="auth-csrf"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
]

if settings.API_DOCS_ENABLED:
    urlpatterns.append(
        path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs")
    )
