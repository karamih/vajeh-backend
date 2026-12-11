from apps.game.models import GameSession
from apps.ranking.service import index_ref_count

# The target is revealed only after a win or a give-up. An abandoned session (left behind by a
# guest merge) never reveals it: that player may never have solved the puzzle.
REVEALS_TARGET = (GameSession.Status.WON, GameSession.Status.GAVE_UP)


def session_state(session: GameSession) -> dict:
    """The SessionState payload of 04-API-SPEC (guesses best first, similarity never included)."""
    guesses = session.guesses.select_related("word").order_by("rank", "index_in_session")
    body = {
        "id": session.pk,
        "mode": session.mode,
        "stage_number": session.stage.number if session.stage_id else None,
        "status": session.status,
        "started_at": session.started_at,
        "guess_count": session.guess_count,
        "hint_count": session.hint_count,
        "best_rank": session.best_rank,
        "ref_count": index_ref_count(session.word_id),
        "guesses": [
            {
                "word": guess.word.text,
                "rank": guess.rank,
                "proximity": guess.proximity,
                "source": guess.source,
                "index": guess.index_in_session,
                "is_win": guess.is_win,
            }
            for guess in guesses
        ],
    }
    if session.status in REVEALS_TARGET:
        body["target_word"] = session.word.text
    return body


def guess_data(guess, *, is_new_best: bool | None = None) -> dict:
    """One guess as the client sees it (similarity is internal and never included)."""
    return {
        "word": guess.word.text,
        "rank": guess.rank,
        "proximity": guess.proximity,
        "source": guess.source,
        "index": guess.index_in_session,
        "is_win": guess.is_win,
        "is_new_best": guess.is_new_best if is_new_best is None else is_new_best,
    }


def session_summary(session) -> dict:
    return {
        "guess_count": session.guess_count,
        "hint_count": session.hint_count,
        "best_rank": session.best_rank,
        "status": session.status,
    }


def guess_response(outcome) -> dict:
    # A repeated word returns the stored row, but is never reported as a new best again.
    return {
        "guess": guess_data(outcome.guess, is_new_best=False if outcome.already_guessed else None),
        "already_guessed": outcome.already_guessed,
        "session": session_summary(outcome.session),
    }


def hint_response(outcome) -> dict:
    return {"guess": guess_data(outcome.guess), "session": session_summary(outcome.session)}


def give_up_response(outcome) -> dict:
    return {
        "target_word": outcome.target_word,
        "neighbors": outcome.neighbors,
        "session": session_summary(outcome.session),
    }
