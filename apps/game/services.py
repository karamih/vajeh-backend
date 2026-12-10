from dataclasses import dataclass

from django.db import transaction
from django.db.models import Max

from apps.core.exceptions import InvalidRequest, LoginRequired, ResourceNotFound, StageLocked
from apps.core.utils import client_ip, hash_ip, truncate_user_agent
from apps.game.access import REASON_LOGIN, STATE_LOCKED
from apps.game.models import GameSession
from apps.game.progress import stage_access_for
from apps.players.models import Player
from apps.puzzles.services import get_today_daily, playable_stages
from apps.ranking.service import get_loaded_index

Status = GameSession.Status


@dataclass(frozen=True)
class ClientInfo:
    user_agent: str = ""
    ip_hash: str = ""


def client_info(request) -> ClientInfo:
    ip = client_ip(request)
    return ClientInfo(
        user_agent=truncate_user_agent(request.META.get("HTTP_USER_AGENT")),
        ip_hash=hash_ip(ip) if ip else "",
    )


def get_owned_session(player: Player, session_id) -> GameSession:
    """The player's session, or ResourceNotFound (never reveals other players' sessions)."""
    session = (
        GameSession.objects.select_related("stage", "word")
        .filter(pk=session_id, player=player)
        .first()
    )
    if session is None:
        raise ResourceNotFound()
    return session


def start_or_resume_session(
    player: Player,
    *,
    mode: str,
    stage_number: int | None = None,
    new_attempt: bool = False,
    client: ClientInfo | None = None,
) -> GameSession:
    """Create or resume a session (04-API-SPEC "Game sessions").

    Daily: one session per player and challenge; it is returned as it is, even when finished.
    Stage: enforces the guest limit and the unlock rule, then returns the in-progress attempt,
    else the latest finished attempt, else creates attempt 1; `new_attempt` forces attempt N+1
    but only when no attempt is in progress.
    """
    client = client or ClientInfo()
    if mode == GameSession.Mode.DAILY:
        return _start_daily(player, new_attempt, client)
    if mode == GameSession.Mode.STAGE:
        return _start_stage(player, stage_number, new_attempt, client)
    raise ValueError(f"unknown mode {mode!r}")


def _lock_player(player: Player) -> None:
    """Serialize session creation per player (two quick taps must not create two sessions)."""
    Player.objects.select_for_update().only("id").get(pk=player.pk)


def _start_daily(player: Player, new_attempt: bool, client: ClientInfo) -> GameSession:
    if new_attempt:
        raise InvalidRequest(details={"new_attempt": ["A daily challenge has a single attempt."]})
    challenge, _ = get_today_daily()
    with transaction.atomic():
        _lock_player(player)
        existing = (
            GameSession.objects.select_related("stage", "word")
            .filter(player=player, daily=challenge)
            .first()
        )
        if existing is not None:
            return existing
        return _create_session(
            player,
            mode=GameSession.Mode.DAILY,
            puzzle={"daily": challenge},
            word_id=challenge.word_id,
            attempt_number=1,
            client=client,
        )


def _start_stage(
    player: Player, stage_number: int | None, new_attempt: bool, client: ClientInfo
) -> GameSession:
    if stage_number is None:
        raise InvalidRequest(
            details={"stage_number": ["This field is required when mode is 'stage'."]}
        )
    stage = playable_stages().filter(number=stage_number).first()
    if stage is None:
        raise ResourceNotFound()
    access = stage_access_for(player, stage.number)
    if access.state == STATE_LOCKED:
        details = {"stage_number": stage.number}
        if access.locked_reason == REASON_LOGIN:
            raise LoginRequired(details=details)
        raise StageLocked(details=details)

    with transaction.atomic():
        _lock_player(player)
        attempts = GameSession.objects.select_related("stage", "word").filter(
            player=player, stage=stage
        )
        active = attempts.filter(status=Status.IN_PROGRESS).first()
        if active is not None:
            if new_attempt:
                raise InvalidRequest(
                    details={"new_attempt": ["Finish or give up the current attempt first."]}
                )
            return active
        if not new_attempt:
            latest = attempts.exclude(status=Status.ABANDONED).order_by("-attempt_number").first()
            if latest is not None:
                return latest
        top = GameSession.objects.filter(player=player, stage=stage).aggregate(
            top=Max("attempt_number")
        )["top"]
        return _create_session(
            player,
            mode=GameSession.Mode.STAGE,
            puzzle={"stage": stage},
            word_id=stage.word_id,
            attempt_number=(top or 0) + 1,
            client=client,
        )


def _create_session(
    player: Player,
    *,
    mode: str,
    puzzle: dict,
    word_id: int,
    attempt_number: int,
    client: ClientInfo,
) -> GameSession:
    get_loaded_index(word_id)  # IndexStale: never create a session nobody can play
    return GameSession.objects.create(
        player=player,
        mode=mode,
        word_id=word_id,
        attempt_number=attempt_number,
        was_guest=player.is_guest,
        platform=player.first_platform,
        user_agent=client.user_agent,
        ip_hash=client.ip_hash,
        locale=player.locale,
        tz_offset_min=player.tz_offset_min,
        **puzzle,
    )
