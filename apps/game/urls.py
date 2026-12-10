from django.urls import path

from apps.game import views

urlpatterns = [
    path("daily/today/", views.DailyTodayView.as_view(), name="daily-today"),
    path("stages/progress/", views.StageProgressView.as_view(), name="stages-progress"),
    path("stages/", views.StageListView.as_view(), name="stages-list"),
]
