from django.urls import path

from apps.accounts import views

urlpatterns = [
    path("providers/", views.ProvidersView.as_view(), name="auth-providers"),
    path("oauth/<slug:provider>/start/", views.OAuthStartView.as_view(), name="auth-oauth-start"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
]
