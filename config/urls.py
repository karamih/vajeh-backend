from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from apps.core import views as core_views

# Only the provider routes of allauth (/accounts/<provider>/login/ and .../login/callback/):
# its HTML login, signup and password pages are deliberately not mounted.
oauth_urlpatterns = [
    path(settings.OAUTH_URL_PREFIX, include(f"allauth.socialaccount.providers.{provider}.urls"))
    for provider in settings.OAUTH_PROVIDERS
]

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/players/", include("apps.players.urls")),
    path("api/v1/", include("apps.game.urls")),
    path("api/v1/analytics/", include("apps.analytics.urls")),
    *oauth_urlpatterns,
    # Must stay LAST: JSON 404 for any unknown /api/ path (also works with DEBUG=True).
    re_path(r"^api/.*$", core_views.api_not_found),
]

handler500 = "apps.core.views.server_error"
