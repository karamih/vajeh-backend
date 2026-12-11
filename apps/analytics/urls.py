from django.urls import path

from apps.analytics import views

urlpatterns = [
    path("events/", views.EventsView.as_view(), name="analytics-events"),
]
