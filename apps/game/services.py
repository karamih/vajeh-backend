import logging
import random
from dataclasses import dataclass
from datetime import datetime
from typing import NoReturn

from django.db import transaction
from django.db.models import Max

from apps.analytics.stats import record_finished_session
from apps.core.exceptions import (
    IndexStale,
    InvalidRequest,
    InvalidWordFormat,
    LoginRequired,
    ResourceNotFound,
    SessionFinished,
    StageLocked,
)
from apps.core.utils import client_ip, hash_ip, now, truncate_user_agent
from apps.game.access import REASON_LOGIN, STATE_LOCKED
from apps.game.constants import INT32_MAX
from apps.game.models import GameSession, Guess, InvalidGuess
from apps.game.progress import stage_access_for
from apps.game.stars import calculate_stars
from apps.gamification.services import CompletionRewards, award_completion
from apps.players.models import Player
from apps.puzzles.services import get_today_daily, playable_stages
from apps.ranking.exceptions import MissingEmbedding
from apps.ranking.hints import pick_hint
from apps.ranking.service import get_loaded_index, neighbor_words, proximity, rank_guess
from apps.words.models import Word
from apps.words.normalization import is_valid_word_format, normalize_word
from apps.words.services import UnknownWord, get_or_embed_word

logger = logging.getLogger(__name__)

RAW_TEXT_MAX = 60
GIVE_UP_NEIGHBORS = 10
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


# --- playing a session -------------------------------------------------------------


@dataclass(frozen=True)
class GuessOutcome:
    guess: Guess
    already_guessed: bool
    session: GameSession


@dataclass(frozen=True)
class HintOutcome:
    guess: Guess
    session: GameSession


@dataclass(frozen=True)
class GiveUpOutcome:
    session: GameSession
    target_word: str
    neighbors: list[str]


def _ms_between(start: datetime, end: datetime) -> int:
    """Whole milliseconds, clamped to the 32-bit range (a session can stay open for months)."""
    return max(0, min(int((end - start).total_seconds() * 1000), INT32_MAX))


def _clean_raw(text: str) -> str:
    """What is stored of the player's input: no NUL bytes (PostgreSQL rejects them), 60 chars."""
    return text.replace("\x00", "")[:RAW_TEXT_MAX]


def _lock_session(player: Player, session_id) -> GameSession:
    """The player's session with a row lock (call inside transaction.atomic).

    Another player's or an unknown session is a 404: nothing is revealed about it.
    """
    session = GameSession.objects.select_for_update().filter(pk=session_id, player=player).first()
    if session is None:
        raise ResourceNotFound()
    return session


def _require_in_progress(session: GameSession) -> None:
    if session.status != Status.IN_PROGRESS:
        raise SessionFinished()


def _merge_active_ms(current: int | None, client_ms: int | None, elapsed_ms: int) -> int | None:
    """Client-reported active time: best effort, never above the real elapsed time and never
    decreasing."""
    if client_ms is None:
        return current
    return max(current or 0, min(client_ms, elapsed_ms))


def _add_guess(
    session: GameSession,
    player: Player,
    word: Word,
    *,
    raw_text: str,
    source: str,
    rank: int,
    similarity: float,
    proximity_value: float,
    is_new_best: bool,
    is_win: bool,
    cache_hit: bool,
    current: datetime,
) -> Guess:
    """Insert a row. Call BEFORE the session counters are incremented (index uses them)."""
    return Guess.objects.create(
        session=session,
        player=player,
        word=word,
        raw_text=_clean_raw(raw_text),
        index_in_session=session.guess_count + session.hint_count + 1,
        source=source,
        rank=rank,
        similarity=float(similarity),
        proximity=proximity_value,
        is_new_best=is_new_best,
        is_win=is_win,
        ms_since_start=_ms_between(session.started_at, current),
        ms_since_prev=_ms_between(session.updated_at, current),  # since the previous write
        embedding_cache_hit=cache_hit,
    )


def _reject(
    player: Player, session_id, raw_word: str, normalized: str, reason: str, error: Exception
) -> NoReturn:
    """Log and count an invalid attempt, then raise the error.

    The log write is committed before the raise (raising inside the block would roll it back).
    Ownership and status are checked first: nothing is logged for another player's session or
    for a finished one.
    """
    with transaction.atomic():
        session = _lock_session(player, session_id)
        _require_in_progress(session)
        InvalidGuess.objects.create(
            session=session,
            player=player,
            raw_text=_clean_raw(raw_word),
            normalized=_clean_raw(normalized),
            reason=reason,
        )
        session.invalid_count += 1
        session.save(update_fields=["invalid_count", "updated_at"])
    raise error


def submit_guess(
    player: Player, session_id, raw_word: str, client_ms: int | None = None
) -> GuessOutcome:
    """Play one word (01-PRODUCT-SPEC section 2.1).

    1. normalize; a malformed word is logged and rejected (422)
    2. find the word and its vector; unknown or blocked words are logged and rejected (422)
       WITHOUT touching the embedder; a known word without a vector is embedded once
    3. in one short transaction: lock the session, require it in progress, return an earlier
       guess of the same word untouched, otherwise rank, store, update counters, detect a win

    Steps 1-2 run before the transaction so a failed provider call keeps its log row (D-045).
    """
    text = normalize_word(raw_word)
    if not is_valid_word_format(text):
        _reject(
            player,
            session_id,
            raw_word,
            text,
            InvalidGuess.Reason.INVALID_FORMAT,
            InvalidWordFormat(),
        )
    try:
        word, _, cache_hit = get_or_embed_word(text, context="guess")
    except UnknownWord as exc:
        _reject(player, session_id, raw_word, text, exc.reason, exc)

    with transaction.atomic():
        session = _lock_session(player, session_id)
        _require_in_progress(session)

        existing = Guess.objects.select_related("word").filter(session=session, word=word).first()
        if existing is not None:
            return GuessOutcome(guess=existing, already_guessed=True, session=session)

        try:
            ranked = rank_guess(session.word_id, word.pk)  # IndexStale rolls everything back
        except MissingEmbedding as exc:
            raise IndexStale() from exc

        current = now()
        is_win = word.pk == session.word_id
        is_new_best = session.best_rank is None or ranked.rank < session.best_rank
        guess = _add_guess(
            session,
            player,
            word,
            raw_text=raw_word,
            source=Guess.Source.GUESS,
            rank=ranked.rank,
            similarity=ranked.similarity,
            proximity_value=ranked.proximity,
            is_new_best=is_new_best,
            is_win=is_win,
            cache_hit=cache_hit,
            current=current,
        )
        session.guess_count += 1
        if is_new_best:
            session.best_rank = ranked.rank
        session.active_ms = _merge_active_ms(
            session.active_ms, client_ms, _ms_between(session.started_at, current)
        )
        if is_win:
            finish_session(session, Status.WON)
        else:
            session.save()
    return GuessOutcome(guess=guess, already_guessed=False, session=session)


def use_hint(player: Player, session_id, *, rng: random.Random | None = None) -> HintOutcome:
    """Reveal one word closer than the player's best row (01-PRODUCT-SPEC section 2.2).

    Stored as a Guess with source='hint': it raises hint_count (never guess_count) and, being
    closer than the best row, it becomes the new best_rank. HintUnavailable (409) when the
    player is already one step away or nothing closer is left.
    """
    rng = rng or random.Random()
    with transaction.atomic():
        session = _lock_session(player, session_id)
        _require_in_progress(session)
        index = get_loaded_index(session.word_id)
        guessed = set(Guess.objects.filter(session=session).values_list("word_id", flat=True))
        hint = pick_hint(index, session.best_rank, guessed, rng)
        word = Word.objects.get(pk=hint.word_id)

        is_new_best = session.best_rank is None or hint.rank < session.best_rank
        guess = _add_guess(
            session,
            player,
            word,
            raw_text=word.text,
            source=Guess.Source.HINT,
            rank=hint.rank,
            similarity=hint.similarity,
            proximity_value=proximity(hint.rank, index.ref_count),
            is_new_best=is_new_best,
            is_win=False,
            cache_hit=True,
            current=now(),
        )
        session.hint_count += 1
        if is_new_best:
            session.best_rank = hint.rank
        session.save()
    return HintOutcome(guess=guess, session=session)


def give_up(player: Player, session_id) -> GiveUpOutcome:
    """End the session as gave_up and reveal the target and its 10 nearest words.

    Neighbors are read after the transaction: if the index is unusable the player still gets
    the answer, with an empty neighbor list.
    """
    with transaction.atomic():
        session = _lock_session(player, session_id)
        _require_in_progress(session)
        finish_session(session, Status.GAVE_UP)
    target = Word.objects.get(pk=session.word_id).text
    return GiveUpOutcome(
        session=session,
        target_word=target,
        neighbors=_neighbors_or_empty(session.word_id, GIVE_UP_NEIGHBORS),
    )


def _neighbors_or_empty(word_id: int, count: int) -> list[str]:
    try:
        return neighbor_words(get_loaded_index(word_id), count)
    except IndexStale:
        return []


def finish_session(session: GameSession, status: str) -> CompletionRewards:
    """Close an in-progress, locked session as won or gave_up and save it.

    Sets ended_at and duration, stars and rewards (win only) and folds the session into the
    stats. Stats problems are logged and never break the game.
    """
    if status not in (Status.WON, Status.GAVE_UP):
        raise ValueError(f"cannot finish a session as {status!r}")
    current = now()
    session.status = status
    session.ended_at = current
    session.duration_ms = _ms_between(session.started_at, current)
    rewards = CompletionRewards()
    if status == Status.WON:
        session.stars = calculate_stars(session.guess_count, session.hint_count)
        rewards = award_completion(session)
        session.xp_awarded = rewards.xp_awarded
        session.is_first_win = rewards.is_first_win
    session.save()
    try:
        with transaction.atomic():  # a savepoint: a stats failure must not abort the game
            record_finished_session(session)
    except Exception:
        logger.exception("could not record stats for session %s", session.pk)
    return rewards
