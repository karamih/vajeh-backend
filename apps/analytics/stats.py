from django.db import connection
from django.db.models import F

from apps.analytics.models import PuzzleStats, WordStats
from apps.core.utils import now
from apps.game.models import GameSession, Guess

FINISHED = (GameSession.Status.WON, GameSession.Status.GAVE_UP)


def record_finished_session(session: GameSession) -> None:
    """Fold a just-finished session into PuzzleStats and WordStats.

    Only first attempts count (a replay would skew the difficulty numbers). Call it exactly
    once, when the session becomes won or gave_up, inside the transaction that finishes it.
    Definitions (the Phase 06 `rebuild_stats` command must recompute exactly these):
    - PuzzleStats: finished first attempts; time = active_ms if reported, else duration_ms
    - WordStats.guess_count / first / last_guessed_at: non-hint guesses in those sessions
    - WordStats.unique_players: players with at least one such session guessing the word
    - WordStats.as_target_plays / as_target_wins: those sessions with the word as target
    """
    if session.attempt_number != 1 or session.status not in FINISHED:
        return
    _record_puzzle(session)
    _record_guessed_words(session)
    _record_target(session)


def _record_puzzle(session: GameSession) -> None:
    key = {"daily_id": session.daily_id} if session.daily_id else {"stage_id": session.stage_id}
    stats, _ = PuzzleStats.objects.get_or_create(**key, defaults={"mode": session.mode})
    won = session.status == GameSession.Status.WON
    time_ms = session.active_ms if session.active_ms is not None else session.duration_ms
    PuzzleStats.objects.filter(pk=stats.pk).update(
        plays=F("plays") + 1,
        wins=F("wins") + (1 if won else 0),
        give_ups=F("give_ups") + (0 if won else 1),
        total_guesses=F("total_guesses") + session.guess_count,
        total_hints=F("total_hints") + session.hint_count,
        total_duration_ms=F("total_duration_ms") + time_ms,
        updated_at=now(),
    )


def _record_guessed_words(session: GameSession) -> None:
    """One upsert for every word guessed in the session (hints are not guesses)."""
    quote = connection.ops.quote_name
    stats = quote(WordStats._meta.db_table)
    guesses = quote(Guess._meta.db_table)
    sessions = quote(GameSession._meta.db_table)
    sql = f"""
        INSERT INTO {stats}
            (word_id, guess_count, unique_players, as_target_plays, as_target_wins,
             first_guessed_at, last_guessed_at, created_at, updated_at)
        SELECT g.word_id,
               1,
               CASE WHEN EXISTS (
                   SELECT 1 FROM {guesses} older
                   JOIN {sessions} s2 ON s2.id = older.session_id
                   WHERE older.player_id = %(player)s
                     AND older.word_id = g.word_id
                     AND older.source = 'guess'
                     AND s2.id <> %(session)s
                     AND s2.attempt_number = 1
                     AND s2.status IN ('won', 'gave_up')
               ) THEN 0 ELSE 1 END,
               0, 0, g.created_at, g.created_at, %(now)s, %(now)s
        FROM {guesses} g
        WHERE g.session_id = %(session)s AND g.source = 'guess'
        ON CONFLICT (word_id) DO UPDATE SET
            guess_count = {stats}.guess_count + EXCLUDED.guess_count,
            unique_players = {stats}.unique_players + EXCLUDED.unique_players,
            first_guessed_at = LEAST({stats}.first_guessed_at, EXCLUDED.first_guessed_at),
            last_guessed_at = GREATEST({stats}.last_guessed_at, EXCLUDED.last_guessed_at),
            updated_at = EXCLUDED.updated_at
    """
    params = {"player": session.player_id, "session": session.pk, "now": now()}
    with connection.cursor() as cursor:
        cursor.execute(sql, params)


def _record_target(session: GameSession) -> None:
    won = session.status == GameSession.Status.WON
    stats, _ = WordStats.objects.get_or_create(word_id=session.word_id)
    WordStats.objects.filter(pk=stats.pk).update(
        as_target_plays=F("as_target_plays") + 1,
        as_target_wins=F("as_target_wins") + (1 if won else 0),
        updated_at=now(),
    )
