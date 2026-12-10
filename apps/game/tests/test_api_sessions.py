from datetime import date, timedelta

import pytest

from apps.core.utils import hash_ip
from apps.game.models import GameSession
from apps.game.tests.factories import DailySessionFactory, StageSessionFactory
from apps.game.tests.helpers import add_daily, add_sessions, build_world
from apps.players.tests.factories import PlayerFactory, UserPlayerFactory
from apps.players.tests.helpers import attach_guest, json_post
from apps.puzzles import services as puzzle_services
from apps.puzzles.tests.factories import StageLevelFactory
from apps.ranking.models import TargetIndex

pytestmark = pytest.mark.django_db

URL = "/api/v1/game/sessions/"
TODAY = date(2026, 12, 5)
STATE_KEYS = {
    "id",
    "mode",
    "stage_number",
    "status",
    "started_at",
    "guess_count",
    "hint_count",
    "best_rank",
    "ref_count",
    "guesses",
}
Status = GameSession.Status


@pytest.fixture(autouse=True)
def _freeze_today(monkeypatch):
    monkeypatch.setattr(puzzle_services, "utc_today", lambda: TODAY)


@pytest.fixture
def world():
    return build_world(5)


@pytest.fixture
def guest(client):
    player = PlayerFactory()
    attach_guest(client, player)
    return player


@pytest.fixture
def member(client):
    player = UserPlayerFactory()
    client.force_login(player.user)
    return player


def start(client, **body):
    return json_post(client, URL, body)


def stage_body(number, **extra):
    return {"mode": "stage", "stage_number": number, **extra}


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def assert_target_hidden(body, target_text):
    assert "target_word" not in body
    assert target_text not in set(strings(body))


def error_of(response):
    return response.json()["error"]


# --- identity and validation ------------------------------------------------------


def test_requires_an_identity(client):
    response = start(client, mode="daily")
    assert response.status_code == 401
    assert error_of(response)["code"] == "player_required"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({}, "mode"),
        ({"mode": "weekly"}, "mode"),
        ({"mode": "stage"}, "stage_number"),
        ({"mode": "stage", "stage_number": 0}, "stage_number"),
        ({"mode": "stage", "stage_number": "x"}, "stage_number"),
        ({"mode": "daily", "stage_number": 1}, "stage_number"),
        ({"mode": "daily", "new_attempt": True}, "new_attempt"),
    ],
)
def test_invalid_payloads_are_rejected(client, guest, world, payload, field):
    response = json_post(client, URL, payload)
    assert response.status_code == 400
    assert error_of(response)["code"] == "validation_error"
    assert field in error_of(response)["details"]
    assert not GameSession.objects.exists()


# --- daily ------------------------------------------------------------------------


def test_daily_session_is_created(client, guest, world):
    challenge = add_daily(world, TODAY)
    response = start(client, mode="daily")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == STATE_KEYS
    assert (body["mode"], body["stage_number"], body["status"]) == ("daily", None, "in_progress")
    assert (body["guess_count"], body["hint_count"], body["best_rank"]) == (0, 0, None)
    assert (body["ref_count"], body["guesses"]) == (40, [])
    assert_target_hidden(body, challenge.word.text)

    session = GameSession.objects.get()
    assert str(session.pk) == body["id"]
    assert (session.player, session.daily, session.word) == (guest, challenge, challenge.word)
    assert (session.mode, session.attempt_number, session.status) == ("daily", 1, "in_progress")
    assert session.stage is None


def test_the_daily_session_records_player_and_client_info(client, guest, world):
    guest.locale, guest.tz_offset_min, guest.first_platform = "en-US", 210, "pwa"
    guest.save()
    add_daily(world, TODAY)
    json_post(
        client,
        URL,
        {"mode": "daily"},
        headers={"User-Agent": "x" * 300},
        REMOTE_ADDR="203.0.113.5",
    )
    session = GameSession.objects.get()
    assert session.user_agent == "x" * 200
    assert session.ip_hash == hash_ip("203.0.113.5")
    assert (session.locale, session.tz_offset_min, session.platform) == ("en-US", 210, "pwa")
    assert session.was_guest is True


def test_a_member_session_is_not_marked_as_guest(client, member, world):
    add_daily(world, TODAY)
    start(client, mode="daily")
    assert GameSession.objects.get().was_guest is False


def test_the_daily_session_is_resumed(client, guest, world):
    add_daily(world, TODAY)
    first = start(client, mode="daily").json()
    second = start(client, mode="daily").json()
    assert second["id"] == first["id"]
    assert GameSession.objects.count() == 1


def test_a_finished_daily_session_is_returned_with_the_target(client, guest, world):
    challenge = add_daily(world, TODAY)
    session = DailySessionFactory(player=guest, daily=challenge, status=Status.WON, best_rank=1)
    body = start(client, mode="daily").json()
    assert body["id"] == str(session.pk)
    assert (body["status"], body["target_word"]) == ("won", challenge.word.text)


def test_the_daily_falls_back_to_the_previous_challenge(client, guest, world):
    yesterday = add_daily(world, TODAY - timedelta(days=1), k=7)
    start(client, mode="daily")
    assert GameSession.objects.get().daily == yesterday


def test_without_any_daily_challenge_it_is_a_404(client, guest, world):
    response = start(client, mode="daily")
    assert response.status_code == 404
    assert error_of(response)["code"] == "daily_unavailable"


def test_each_player_gets_their_own_daily_session(client, guest, world):
    challenge = add_daily(world, TODAY)
    DailySessionFactory(daily=challenge)  # someone else's session
    start(client, mode="daily")
    assert GameSession.objects.filter(daily=challenge).count() == 2


# --- stage: access ----------------------------------------------------------------


def test_stage_one_session_is_created(client, guest, world):
    body = start(client, **stage_body(1)).json()
    assert set(body) == STATE_KEYS
    assert (body["mode"], body["stage_number"], body["status"]) == ("stage", 1, "in_progress")
    assert (body["guesses"], body["ref_count"]) == ([], 40)
    assert_target_hidden(body, world.stages[0].word.text)

    session = GameSession.objects.get()
    assert (session.stage, session.word, session.attempt_number) == (
        world.stages[0],
        world.stages[0].word,
        1,
    )
    assert session.daily is None


def test_an_unknown_stage_is_a_404(client, guest, world):
    response = start(client, **stage_body(99))
    assert response.status_code == 404
    assert error_of(response)["code"] == "not_found"


def test_a_stage_that_is_not_built_is_a_404(client, guest, world):
    StageLevelFactory(number=9, is_approved=True)  # approved but never built
    assert start(client, **stage_body(9)).status_code == 404


def test_a_stage_is_locked_until_the_previous_one_is_won(client, guest, world):
    response = start(client, **stage_body(2))
    assert response.status_code == 403
    assert error_of(response)["code"] == "stage_locked"
    assert error_of(response)["details"] == {"stage_number": 2}
    assert not GameSession.objects.exists()

    add_sessions(guest, world.stages[:1])
    assert start(client, **stage_body(2)).status_code == 200


def test_a_guest_cannot_pass_the_stage_limit(client, guest, world):
    add_sessions(guest, world.stages[:3])  # stages 1-3 won
    response = start(client, **stage_body(4))
    assert response.status_code == 403
    assert error_of(response)["code"] == "login_required"
    assert error_of(response)["details"] == {"stage_number": 4}
    assert start(client, **stage_body(3, new_attempt=True)).status_code == 200  # within the limit


def test_a_guest_above_the_limit_gets_login_required_even_when_the_previous_is_unwon(
    client, guest, world
):
    response = start(client, **stage_body(5))
    assert error_of(response)["code"] == "login_required"


def test_a_member_may_play_beyond_the_guest_limit(client, member, world):
    add_sessions(member, world.stages[:3])
    assert start(client, **stage_body(4)).status_code == 200


def test_a_member_still_needs_the_previous_stage(client, member, world):
    assert error_of(start(client, **stage_body(4)))["code"] == "stage_locked"


# --- stage: resume and attempts ---------------------------------------------------


def test_an_in_progress_stage_session_is_resumed(client, guest, world):
    first = start(client, **stage_body(1)).json()
    second = start(client, **stage_body(1)).json()
    assert second["id"] == first["id"]
    assert GameSession.objects.count() == 1


def test_new_attempt_is_refused_while_one_is_in_progress(client, guest, world):
    start(client, **stage_body(1))
    response = start(client, **stage_body(1, new_attempt=True))
    assert response.status_code == 400
    assert error_of(response)["code"] == "validation_error"
    assert "new_attempt" in error_of(response)["details"]
    assert GameSession.objects.count() == 1


def test_a_finished_attempt_is_returned_when_no_new_one_is_requested(client, guest, world):
    session = StageSessionFactory(player=guest, stage=world.stages[0], status=Status.GAVE_UP)
    body = start(client, **stage_body(1)).json()
    assert body["id"] == str(session.pk)
    assert (body["status"], body["target_word"]) == ("gave_up", world.stages[0].word.text)
    assert GameSession.objects.count() == 1


def test_new_attempt_after_a_give_up_creates_the_next_attempt(client, guest, world):
    old = StageSessionFactory(player=guest, stage=world.stages[0], status=Status.GAVE_UP)
    body = start(client, **stage_body(1, new_attempt=True)).json()
    assert body["id"] != str(old.pk)
    assert body["status"] == "in_progress"
    assert_target_hidden(body, world.stages[0].word.text)
    assert sorted(GameSession.objects.values_list("attempt_number", flat=True)) == [1, 2]
    old.refresh_from_db()
    assert old.status == Status.GAVE_UP


def test_a_won_stage_can_be_replayed_with_a_new_attempt(client, guest, world):
    add_sessions(guest, world.stages[:1])
    body = start(client, **stage_body(1, new_attempt=True)).json()
    assert body["status"] == "in_progress"
    assert GameSession.objects.filter(stage=world.stages[0]).count() == 2


def test_a_won_stage_returns_the_win_without_a_new_attempt(client, guest, world):
    add_sessions(guest, world.stages[:1])
    body = start(client, **stage_body(1)).json()
    assert (body["status"], body["target_word"]) == ("won", world.stages[0].word.text)
    assert GameSession.objects.count() == 1


def test_new_attempt_without_any_previous_attempt_just_starts_attempt_one(client, guest, world):
    start(client, **stage_body(1, new_attempt=True))
    assert GameSession.objects.get().attempt_number == 1


def test_attempt_numbers_keep_counting_up(client, guest, world):
    for expected in (1, 2, 3):
        body = start(client, **stage_body(1, new_attempt=True)).json()
        GameSession.objects.filter(pk=body["id"]).update(status=Status.GAVE_UP)
        assert GameSession.objects.get(pk=body["id"]).attempt_number == expected


def test_abandoned_attempts_are_ignored_when_resuming_but_counted_for_numbering(
    client, guest, world
):
    stage = world.stages[0]
    won = add_sessions(guest, [stage], attempt_number=1)[0]
    add_sessions(guest, [stage], status=Status.ABANDONED, attempt_number=2)
    assert start(client, **stage_body(1)).json()["id"] == str(won.pk)
    start(client, **stage_body(1, new_attempt=True))
    assert GameSession.objects.filter(status=Status.IN_PROGRESS).get().attempt_number == 3


def test_attempts_are_per_player(client, guest, world):
    StageSessionFactory(stage=world.stages[0], status=Status.GAVE_UP)  # someone else's
    start(client, **stage_body(1))
    assert GameSession.objects.get(player=guest).attempt_number == 1


# --- index readiness --------------------------------------------------------------


def test_no_session_is_created_when_the_index_is_stale(client, guest, world):
    world.ref.version.is_active = False
    world.ref.version.save()
    response = start(client, **stage_body(1))
    assert response.status_code == 503
    assert error_of(response)["code"] == "index_stale"
    assert not GameSession.objects.exists()


def test_no_session_is_created_without_an_index(client, guest, world):
    TargetIndex.objects.all().delete()
    assert error_of(start(client, **stage_body(1)))["code"] == "index_stale"
    assert not GameSession.objects.exists()


def test_an_existing_session_can_be_resumed_even_with_a_stale_index(client, guest, world):
    first = start(client, **stage_body(1)).json()
    world.ref.version.is_active = False
    world.ref.version.save()
    second = start(client, **stage_body(1))
    assert second.status_code == 200
    assert second.json()["id"] == first["id"]


def test_the_daily_needs_an_index_too(client, guest, world):
    add_daily(world, TODAY)
    world.ref.version.is_active = False
    world.ref.version.save()
    assert error_of(start(client, mode="daily"))["code"] == "index_stale"


# --- cost -------------------------------------------------------------------------


def test_starting_a_session_costs_a_bounded_number_of_queries(
    client, guest, world, django_assert_max_num_queries
):
    start(client, **stage_body(1))  # warms the index cache
    GameSession.objects.all().delete()
    with django_assert_max_num_queries(25):
        assert start(client, **stage_body(1)).status_code == 200
