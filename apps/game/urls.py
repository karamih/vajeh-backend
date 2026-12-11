from django.urls import path

from apps.game import views

urlpatterns = [
    path("daily/today/", views.DailyTodayView.as_view(), name="daily-today"),
    path("stages/progress/", views.StageProgressView.as_view(), name="stages-progress"),
    path("stages/", views.StageListView.as_view(), name="stages-list"),
    path("game/sessions/", views.SessionStartView.as_view(), name="sessions-start"),
    path(
        "game/sessions/<uuid:session_id>/",
        views.SessionDetailView.as_view(),
        name="sessions-detail",
    ),
    path(
        "game/sessions/<uuid:session_id>/guesses/",
        views.GuessCreateView.as_view(),
        name="sessions-guesses",
    ),
    path(
        "game/sessions/<uuid:session_id>/hint/",
        views.HintView.as_view(),
        name="sessions-hint",
    ),
    path(
        "game/sessions/<uuid:session_id>/give-up/",
        views.GiveUpView.as_view(),
        name="sessions-give-up",
    ),
    path(
        "game/sessions/<uuid:session_id>/result/",
        views.ResultView.as_view(),
        name="sessions-result",
    ),
]
