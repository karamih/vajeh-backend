import math
from datetime import timedelta

import pytest
from django.test import Client

from apps.core.utils import now
from apps.embeddings.models import EmbeddingCallLog
from apps.game.models import GameSession, Guess, InvalidGuess
from apps.game.tests.factories import StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory
from apps.players.tests.helpers import attach_guest, json_post
from apps.words.tests.factories import WordEmbeddingFactory, WordFactory

pytestmark = pytest.mark.django_db
Status = GameSession.Status

GUESS_KEYS = {"word", "rank", "proximity", "source", "index", "is_win", "is_new_best"}
SUMMARY_KEYS = {"guess_count", "hint_count", "best_rank", "status"}


@pytest.fixture
def world():
    return build_world(5)  # stage 1's target is reference word 0; word k has rank k + 1


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


@pytest.fixture
def session(guest, world):
    return StageSessionFactory(player=guest, stage=world.stages[0])


def url(session, action="guesses"):
    return f"/api/v1/game/sessions/{session.pk}/{action}/"


def guess(client, session, word, **extra):
    return json_post(client, url(session), {"word": word, **extra})


def text(world, k):
    return world.ref.words[k].text


def error_of(response):
    return response.json()["error"]


def strings(value):
    """Every key and string value of a JSON payload, as a set of whole strings."""
    found = set()
    if isinstance(value, str):
        found.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            found.add(key)
            found |= strings(item)
    elif isinstance(value, list):
        for item in value:
            found |= strings(item)
    return found


# --- the happy path ---------------------------------------------------------------


def test_requires_an_identity(world):
    other = StageSessionFactory(stage=world.stages[0])
    response = guess(Client(), other, "anything")
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


def test_a_guess_is_ranked_and_stored(client, guest, world, session):
    response = guess(client, session, text(world, 5))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"guess", "already_guessed", "session"}
    assert set(body["guess"]) == GUESS_KEYS
    assert body["guess"] == {
        "word": text(world, 5),
        "rank": 6,
        "proximity": pytest.approx(1 - math.log(6) / math.log(40)),
        "source": "guess",
        "index": 1,
        "is_win": False,
        "is_new_best": True,
    }
    assert body["already_guessed"] is False
    assert set(body["session"]) == SUMMARY_KEYS
    assert body["session"] == {
        "guess_count": 1,
        "hint_count": 0,
        "best_rank": 6,
        "status": "in_progress",
    }

    row = Guess.objects.get()
    assert (row.session, row.player, row.word) == (session, guest, world.ref.words[5])
    assert (row.raw_text, row.rank, row.source) == (text(world, 5), 6, "guess")
    assert row.similarity == pytest.approx(math.cos(5 * world.ref.step), abs=1e-6)
    assert row.embedding_cache_hit is True
    assert row.is_win is False
    assert row.ms_since_start >= 0 and row.ms_since_prev >= 0
    session.refresh_from_db()
    assert (session.guess_count, session.best_rank, session.invalid_count) == (1, 6, 0)


def test_the_response_never_exposes_similarity_or_the_target(client, world, session):
    response = guess(client, session, text(world, 5))
    body = response.json()
    assert "similarity" not in response.content.decode()
    assert "target_word" not in body
    assert text(world, 0) not in strings(body)


def test_the_input_is_normalized_but_stored_as_typed(client, world, session):
    typed = text(world, 5).upper()
    response = guess(client, session, f"  {typed} ")
    assert response.json()["guess"]["word"] == text(world, 5)
    assert Guess.objects.get().raw_text == typed


def test_new_best_and_counters_over_several_guesses(client, world, session):
    sequence = [(10, 11, True), (20, 21, False), (3, 4, True), (15, 16, False)]
    for position, (k, rank, is_new_best) in enumerate(sequence, start=1):
        body = guess(client, session, text(world, k)).json()
        assert (body["guess"]["rank"], body["guess"]["is_new_best"]) == (rank, is_new_best)
        assert body["guess"]["index"] == position
        assert body["session"]["guess_count"] == position
    assert body["session"]["best_rank"] == 4


def test_repeating_a_word_returns_the_stored_row_without_counting_it(client, world, session):
    first = guess(client, session, text(world, 5)).json()
    again = guess(client, session, text(world, 5).upper()).json()
    assert again["already_guessed"] is True
    assert again["guess"]["rank"] == first["guess"]["rank"]
    assert again["guess"]["index"] == first["guess"]["index"]
    assert again["guess"]["is_new_best"] is False  # never re-triggers the "new best" effects
    assert again["session"]["guess_count"] == 1
    assert Guess.objects.count() == 1


# --- winning ----------------------------------------------------------------------


def test_guessing_the_target_wins(client, world, session):
    response = guess(client, session, text(world, 0))
    assert response.status_code == 200
    body = response.json()
    assert body["guess"]["rank"] == 1
    assert body["guess"]["proximity"] == 1.0
    assert body["guess"]["is_win"] is True
    assert body["session"] == {
        "guess_count": 1,
        "hint_count": 0,
        "best_rank": 1,
        "status": "won",
    }
    session.refresh_from_db()
    assert session.status == Status.WON
    assert session.ended_at is not None
    assert session.duration_ms >= 0
    assert (session.stars, session.xp_awarded, session.is_first_win) == (3, 0, False)
    assert Guess.objects.get().is_win is True

    state = client.get(f"/api/v1/game/sessions/{session.pk}/").json()
    assert state["status"] == "won"
    assert state["target_word"] == text(world, 0)


def test_many_guesses_cost_stars(client, world, session):
    for k in range(1, 31):  # 30 wrong guesses, then the win: 31 guesses, no hints -> 2 stars
        guess(client, session, text(world, k))
    guess(client, session, text(world, 0))
    session.refresh_from_db()
    assert (session.guess_count, session.stars) == (31, 2)


@pytest.mark.parametrize("status", [Status.WON, Status.GAVE_UP, Status.ABANDONED])
def test_a_finished_session_refuses_everything(client, world, session, status):
    session.status = status
    session.save()
    for word in (text(world, 5), "zzzzqx", "bad word"):
        response = guess(client, session, word)
        assert response.status_code == 409
        assert error_of(response)["code"] == "session_finished"
    assert not Guess.objects.exists()
    assert not InvalidGuess.objects.exists()  # nothing is logged for a finished session


# --- invalid attempts -------------------------------------------------------------


@pytest.mark.parametrize("bad", ["two words", "ab1", "a", "x" * 31, "ocean!", "café"])
def test_a_malformed_word_is_logged_and_counted(client, world, session, fake_embedder, bad):
    response = guess(client, session, bad)
    assert response.status_code == 422
    assert error_of(response)["code"] == "invalid_word_format"
    row = InvalidGuess.objects.get()
    assert (row.reason, row.session, row.raw_text) == ("invalid_format", session, bad)
    session.refresh_from_db()
    assert (session.invalid_count, session.guess_count) == (1, 0)
    assert not Guess.objects.exists()
    assert fake_embedder.calls == []


def test_an_unknown_word_never_reaches_the_embedder(client, world, session, fake_embedder):
    response = guess(client, session, "ZZZZqx")
    assert response.status_code == 422
    assert error_of(response)["code"] == "word_not_found"
    row = InvalidGuess.objects.get()
    assert (row.reason, row.raw_text, row.normalized) == ("not_found", "ZZZZqx", "zzzzqx")
    session.refresh_from_db()
    assert (session.invalid_count, session.guess_count) == (1, 0)
    assert fake_embedder.calls == []
    assert not EmbeddingCallLog.objects.exists()


def test_a_blocked_word_is_not_found_even_with_a_vector(client, world, session, fake_embedder):
    WordEmbeddingFactory(word=WordFactory(text="rude", is_blocked=True))
    response = guess(client, session, "rude")
    assert error_of(response)["code"] == "word_not_found"
    assert error_of(response)["details"] == {}  # the reason is never sent to the client
    assert InvalidGuess.objects.get().reason == "blocked"
    assert fake_embedder.calls == []


def test_invalid_attempts_add_up(client, world, session):
    for word in ("zzzzqx", "bad word", "qqqqqz"):
        guess(client, session, word)
    session.refresh_from_db()
    assert session.invalid_count == 3
    assert InvalidGuess.objects.count() == 3


def test_long_input_is_truncated_in_the_log(client, world, session):
    guess(client, session, "x" * 100)
    row = InvalidGuess.objects.get()
    assert len(row.raw_text) == 60
    assert len(row.normalized) == 60


@pytest.mark.parametrize(
    "payload",
    [{}, {"word": ""}, {"word": "   "}, {"word": None}, {"word": "x" * 101}],
    ids=["missing", "empty", "blank", "null", "too_long"],
)
def test_a_missing_or_blank_word_is_a_plain_400_and_not_logged(client, session, payload):
    response = json_post(client, url(session), payload)
    assert response.status_code == 400
    assert error_of(response)["code"] == "validation_error"
    assert "word" in error_of(response)["details"]
    assert not InvalidGuess.objects.exists()
    session.refresh_from_db()
    assert session.invalid_count == 0


@pytest.mark.parametrize("client_ms", [-1, "abc", 2**31, 1.5])
def test_a_bad_client_ms_is_rejected(client, world, session, client_ms):
    response = json_post(client, url(session), {"word": text(world, 5), "client_ms": client_ms})
    assert response.status_code == 400
    assert "client_ms" in error_of(response)["details"]
    assert not Guess.objects.exists()


# --- lazy embedding ---------------------------------------------------------------


def test_a_valid_but_uncached_word_is_embedded_exactly_once(client, world, session, fake_embedder):
    WordFactory(text="plainword")
    other = PlayerFactory()
    other_client = attach_guest(Client(), other)
    other_session = StageSessionFactory(player=other, stage=world.stages[0])

    first = guess(client, session, "plainword")
    assert first.status_code == 200
    assert fake_embedder.calls == [["plainword"]]
    assert 2 <= first.json()["guess"]["rank"] <= 41
    assert Guess.objects.get(session=session).embedding_cache_hit is False

    second = guess(other_client, other_session, "plainword")
    assert second.status_code == 200
    assert fake_embedder.calls == [["plainword"]]  # the second player triggered no call
    assert Guess.objects.get(session=other_session).embedding_cache_hit is True
    assert second.json()["guess"]["rank"] == first.json()["guess"]["rank"]
    assert EmbeddingCallLog.objects.count() == 1


def test_an_embedding_failure_is_a_503_and_keeps_its_log(
    client, world, session, fake_embedder, monkeypatch
):
    WordFactory(text="plainword")

    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)
    response = guess(client, session, "plainword")
    assert response.status_code == 503
    assert error_of(response)["code"] == "embedding_unavailable"
    log = EmbeddingCallLog.objects.get()
    assert (log.success, log.context) == (False, "guess")
    session.refresh_from_db()
    assert (session.guess_count, session.invalid_count) == (0, 0)
    assert not Guess.objects.exists()


def test_a_stale_index_is_a_503_and_nothing_is_stored(client, world, session):
    world.ref.version.is_active = False
    world.ref.version.save()
    response = guess(client, session, text(world, 5))
    assert response.status_code == 503
    assert error_of(response)["code"] == "index_stale"
    session.refresh_from_db()
    assert session.guess_count == 0
    assert not Guess.objects.exists()


# --- ownership --------------------------------------------------------------------


def test_another_players_session_is_a_404(client, guest, world):
    other = StageSessionFactory(stage=world.stages[0])
    response = guess(client, other, text(world, 5))
    assert response.status_code == 404
    assert error_of(response)["code"] == "not_found"
    assert not Guess.objects.exists()


def test_invalid_words_on_another_players_session_leave_no_trace(client, guest, world):
    other = StageSessionFactory(stage=world.stages[0])
    for word in ("zzzzqx", "bad word"):
        assert guess(client, other, word).status_code == 404
    assert not InvalidGuess.objects.exists()
    other.refresh_from_db()
    assert other.invalid_count == 0


def test_an_unknown_session_is_a_404(client, guest):
    response = json_post(
        client,
        "/api/v1/game/sessions/00000000-0000-0000-0000-000000000000/guesses/",
        {"word": "ab"},
    )
    assert response.status_code == 404


# --- active time ------------------------------------------------------------------


def test_active_ms_is_best_effort_capped_and_never_decreases(client, world, session):
    GameSession.objects.filter(pk=session.pk).update(started_at=now() - timedelta(seconds=10))

    guess(client, session, text(world, 5), client_ms=4000)
    session.refresh_from_db()
    assert session.active_ms == 4000

    guess(client, session, text(world, 6), client_ms=10**9)  # absurd: capped by real elapsed time
    session.refresh_from_db()
    assert 10_000 <= session.active_ms <= 20_000
    capped = session.active_ms

    guess(client, session, text(world, 7), client_ms=100)  # smaller: ignored
    session.refresh_from_db()
    assert session.active_ms == capped


def test_active_ms_stays_unset_without_client_ms(client, world, session):
    guess(client, session, text(world, 5))
    session.refresh_from_db()
    assert session.active_ms is None


def test_a_very_old_session_does_not_overflow_the_ms_columns(client, world, session):
    GameSession.objects.filter(pk=session.pk).update(started_at=now() - timedelta(days=100))
    assert guess(client, session, text(world, 5)).status_code == 200
    assert guess(client, session, text(world, 0)).status_code == 200  # the win stores duration_ms
    session.refresh_from_db()
    assert session.status == Status.WON
    assert session.duration_ms == 2_147_483_647


# --- cost -------------------------------------------------------------------------


def test_a_warm_guess_costs_a_handful_of_queries(
    client, world, session, django_assert_max_num_queries
):
    guess(client, session, text(world, 5))  # warms the index cache
    # In production this is 8 statements; the test runner adds 2 for the savepoint.
    with django_assert_max_num_queries(11):
        assert guess(client, session, text(world, 6)).status_code == 200
