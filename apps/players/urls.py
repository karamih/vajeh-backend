from django.urls import path

from apps.players import views

urlpatterns = [
    path("bootstrap/", views.BootstrapView.as_view(), name="players-bootstrap"),
    path("me/", views.MeView.as_view(), name="players-me"),
]
