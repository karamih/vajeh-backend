from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.response import Response

from apps.game.models import GameSession
from apps.game.pagination import StagePagination
from apps.game.progress import daily_session_summary, stage_list_items, stage_progress
from apps.game.result import build_result
from apps.game.serializers import (
    DailyTodaySerializer,
    GiveUpResponseSerializer,
    GuessRequestSerializer,
    GuessResponseSerializer,
    HintResponseSerializer,
    ResultSerializer,
    SessionStartSerializer,
    SessionStateSerializer,
    StageListItemSerializer,
    StageProgressSerializer,
)
from apps.game.services import (
    client_info,
    get_owned_session,
    give_up,
    start_or_resume_session,
    submit_guess,
    use_hint,
)
from apps.game.state import give_up_response, guess_response, hint_response, session_state
from apps.game.throttles import GuessThrottle, HintThrottle
from apps.players.api import PlayerAPIView
from apps.players.authentication import PlayerAuthentication
from apps.players.permissions import HasPlayer
from apps.puzzles.services import get_today_daily, playable_stages


class DailyTodayView(PlayerAPIView):
    @extend_schema(operation_id="daily_today", responses={200: DailyTodaySerializer})
    def get(self, request):
        challenge, is_fallback = get_today_daily()
        body = {
            "challenge_id": challenge.pk,
            "number": challenge.number,
            "date": challenge.date,
            "is_fallback": is_fallback,
            "session": daily_session_summary(request.player, challenge),
        }
        return Response(DailyTodaySerializer(body).data)


class StageProgressView(PlayerAPIView):
    @extend_schema(operation_id="stages_progress", responses={200: StageProgressSerializer})
    def get(self, request):
        progress = stage_progress(request.player)
        body = {
            "total": progress.total,
            "completed": progress.completed,
            "highest_unlocked": progress.highest_unlocked,
            "total_stars": progress.total_stars,
            "guest_limit": settings.GUEST_STAGE_LIMIT,
            "is_guest": request.player.is_guest,
        }
        return Response(StageProgressSerializer(body).data)


class StageListView(generics.ListAPIView):
    authentication_classes = [PlayerAuthentication]
    permission_classes = [HasPlayer]
    pagination_class = StagePagination
    serializer_class = StageListItemSerializer

    def get_queryset(self):
        return playable_stages().only("id", "number")

    @extend_schema(
        operation_id="stages_list",
        parameters=[
            OpenApiParameter(
                "around",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                description="Return the page that contains this stage number (overrides `page`).",
            )
        ],
    )
    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        items = stage_list_items(request.player, page)
        return self.get_paginated_response(self.get_serializer(items, many=True).data)


class SessionStartView(PlayerAPIView):
    @extend_schema(
        operation_id="game_sessions_start",
        request=SessionStartSerializer,
        responses={200: SessionStateSerializer},
    )
    def post(self, request):
        serializer = SessionStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = start_or_resume_session(
            request.player, client=client_info(request), **serializer.validated_data
        )
        return Response(SessionStateSerializer(session_state(session)).data)


class SessionDetailView(PlayerAPIView):
    @extend_schema(operation_id="game_sessions_retrieve", responses={200: SessionStateSerializer})
    def get(self, request, session_id):
        session = get_owned_session(request.player, session_id)
        return Response(SessionStateSerializer(session_state(session)).data)


class GuessCreateView(PlayerAPIView):
    throttle_classes = [GuessThrottle]

    @extend_schema(
        operation_id="game_sessions_guess",
        request=GuessRequestSerializer,
        responses={200: GuessResponseSerializer},
    )
    def post(self, request, session_id):
        serializer = GuessRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        outcome = submit_guess(request.player, session_id, data["word"], data.get("client_ms"))
        body = guess_response(outcome)
        if outcome.session.status == GameSession.Status.WON:
            body["result"] = build_result(outcome.session, request.player)
        return Response(GuessResponseSerializer(body).data)


class HintView(PlayerAPIView):
    throttle_classes = [HintThrottle]

    @extend_schema(
        operation_id="game_sessions_hint", request=None, responses={200: HintResponseSerializer}
    )
    def post(self, request, session_id):
        outcome = use_hint(request.player, session_id)
        return Response(HintResponseSerializer(hint_response(outcome)).data)


class GiveUpView(PlayerAPIView):
    @extend_schema(
        operation_id="game_sessions_give_up",
        request=None,
        responses={200: GiveUpResponseSerializer},
    )
    def post(self, request, session_id):
        outcome = give_up(request.player, session_id)
        return Response(GiveUpResponseSerializer(give_up_response(outcome)).data)


class ResultView(PlayerAPIView):
    @extend_schema(operation_id="game_sessions_result", responses={200: ResultSerializer})
    def get(self, request, session_id):
        session = get_owned_session(request.player, session_id)
        return Response(ResultSerializer(build_result(session, request.player)).data)
