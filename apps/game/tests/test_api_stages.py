import pytest

from apps.game.models import GameSession
from apps.game.tests.helpers import add_sessions
from apps.players.tests.factories import PlayerFactory, UserPlayerFactory
from apps.players.tests.helpers import attach_guest
from apps.puzzles.tests.factories import StageLevelFactory
from apps.puzzles.tests.helpers import make_playable_stages
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

PROGRESS = "/api/v1/stages/progress/"
LIST = "/api/v1/stages/"
ITEM_KEYS = {"number", "state", "locked_reason", "stars", "best_guess_count"}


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


def summary(response):
    return [(i["number"], i["state"], i["locked_reason"]) for i in response.json()["results"]]


# --- identity ---------------------------------------------------------------------


@pytest.mark.parametrize("url", [PROGRESS, LIST])
def test_both_endpoints_require_an_identity(client, url):
    response = client.get(url)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "player_required"


# --- /stages/progress/ ------------------------------------------------------------


def test_progress_for_a_new_guest(client, guest):
    make_playable_stages(6)
    assert client.get(PROGRESS).json() == {
        "total": 6,
        "completed": 0,
        "highest_unlocked": 1,
        "total_stars": 0,
        "guest_limit": 3,
        "is_guest": True,
    }


def test_progress_after_wins(client, guest):
    stages = make_playable_stages(6)
    add_sessions(guest, stages[:1], stars=3)
    add_sessions(guest, stages[1:2], stars=1)
    body = client.get(PROGRESS).json()
    assert (body["completed"], body["highest_unlocked"], body["total_stars"]) == (2, 3, 4)


def test_progress_ignores_unfinished_sessions_and_other_players(client, guest):
    stages = make_playable_stages(3)
    add_sessions(guest, stages[:1], status=GameSession.Status.IN_PROGRESS)
    add_sessions(guest, stages[1:2], status=GameSession.Status.GAVE_UP)
    add_sessions(PlayerFactory(), stages)
    body = client.get(PROGRESS).json()
    assert (body["completed"], body["highest_unlocked"], body["total_stars"]) == (0, 1, 0)


def test_progress_for_a_member(client, member):
    make_playable_stages(4)
    body = client.get(PROGRESS).json()
    assert body["is_guest"] is False
    assert body["total"] == 4


def test_progress_follows_the_guest_limit_setting(client, guest, settings):
    settings.GUEST_STAGE_LIMIT = 5
    assert client.get(PROGRESS).json()["guest_limit"] == 5


def test_progress_without_any_stage(client, guest):
    body = client.get(PROGRESS).json()
    assert (body["total"], body["completed"], body["highest_unlocked"]) == (0, 0, 0)


def test_progress_ignores_stages_that_are_not_playable(client, guest):
    make_playable_stages(2)
    StageLevelFactory(number=3, is_approved=True)
    assert client.get(PROGRESS).json()["total"] == 2


# --- /stages/ ---------------------------------------------------------------------


def test_list_shape_and_states_for_a_guest(client, guest):
    stages = make_playable_stages(6)
    add_sessions(guest, stages[:2], stars=2, guess_count=15)
    response = client.get(LIST)
    body = response.json()
    assert response.status_code == 200
    assert (body["count"], body["next"], body["previous"]) == (6, None, None)
    assert all(set(item) == ITEM_KEYS for item in body["results"])
    assert summary(response) == [
        (1, "completed", None),
        (2, "completed", None),
        (3, "unlocked", None),
        (4, "locked", "login_required"),
        (5, "locked", "login_required"),
        (6, "locked", "login_required"),
    ]
    first = body["results"][0]
    assert (first["stars"], first["best_guess_count"]) == (2, 15)
    assert body["results"][2]["stars"] is None


def test_a_member_is_not_limited_to_the_guest_stages(client, member):
    stages = make_playable_stages(6)
    add_sessions(member, stages[:3])
    assert summary(client.get(LIST)) == [
        (1, "completed", None),
        (2, "completed", None),
        (3, "completed", None),
        (4, "unlocked", None),
        (5, "locked", "previous_stage"),
        (6, "locked", "previous_stage"),
    ]


def test_the_list_is_paginated(client, member):
    make_playable_stages(120)
    first = client.get(LIST).json()
    assert (first["count"], len(first["results"])) == (120, 50)
    assert first["results"][0]["number"] == 1
    assert first["previous"] is None
    assert "page=2" in first["next"]
    third = client.get(LIST, {"page": 3}).json()
    assert [i["number"] for i in third["results"]] == list(range(101, 121))
    assert third["next"] is None


def test_page_size_is_honoured_and_capped(client, member):
    make_playable_stages(130)
    assert len(client.get(LIST, {"page_size": 10}).json()["results"]) == 10
    assert len(client.get(LIST, {"page_size": 1000}).json()["results"]) == 100


def test_a_page_beyond_the_end_is_a_404(client, member):
    make_playable_stages(5)
    response = client.get(LIST, {"page": 2})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_the_first_stage_of_a_page_depends_on_the_last_of_the_previous_page(client, member):
    stages = make_playable_stages(120)
    add_sessions(member, stages[:50])  # stages 1-50 won
    page_two = client.get(LIST, {"page": 2}).json()["results"]
    assert (page_two[0]["number"], page_two[0]["state"]) == (51, "unlocked")
    assert page_two[1]["state"] == "locked"

    other = UserPlayerFactory()
    add_sessions(other, stages[:49])  # stage 50 is missing
    client.force_login(other.user)
    page_two = client.get(LIST, {"page": 2}).json()["results"]
    assert (page_two[0]["number"], page_two[0]["state"]) == (51, "locked")


@pytest.mark.parametrize(
    ("around", "page_first", "page_last"),
    [(1, 1, 50), (50, 1, 50), (51, 51, 100), (75, 51, 100), (120, 101, 120), (9999, 101, 120)],
)
def test_around_returns_the_page_with_that_stage(client, member, around, page_first, page_last):
    make_playable_stages(120)
    numbers = [i["number"] for i in client.get(LIST, {"around": around}).json()["results"]]
    assert (numbers[0], numbers[-1]) == (page_first, page_last)


def test_around_wins_over_page(client, member):
    make_playable_stages(120)
    results = client.get(LIST, {"around": 75, "page": 3}).json()["results"]
    assert results[0]["number"] == 51


def test_around_follows_positions_when_numbers_have_gaps(client, member):
    make_playable_stages(2)
    make_playable_stages(1, start=100, prefix="far")  # numbers 1, 2, 100
    results = client.get(LIST, {"around": 100, "page_size": 2}).json()["results"]
    assert [i["number"] for i in results] == [100]


@pytest.mark.parametrize("bad", ["0", "-3", "abc", "1.5", ""])
def test_around_must_be_a_positive_integer(client, member, bad):
    make_playable_stages(3)
    response = client.get(LIST, {"around": bad})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "around" in error["details"]


def test_an_empty_catalogue_gives_an_empty_page(client, member):
    body = client.get(LIST).json()
    assert (body["count"], body["results"]) == (0, [])


def test_only_playable_stages_are_listed(client, member):
    make_playable_stages(2)
    StageLevelFactory(number=3, is_approved=True)  # approved, never built
    assert [i["number"] for i in client.get(LIST).json()["results"]] == [1, 2]


def test_the_target_word_is_never_listed(client, member):
    stages = make_playable_stages(2)
    stages[0].word.text = "lighthouse"
    stages[0].word.save()
    assert "lighthouse" not in client.get(LIST).content.decode()
    assert "lighthouse" not in client.get(PROGRESS).content.decode()


def test_query_counts_stay_small(client, member, django_assert_max_num_queries):
    make_playable_stages(60)
    with django_assert_max_num_queries(8):
        assert client.get(LIST).status_code == 200
    with django_assert_max_num_queries(8):
        assert client.get(LIST, {"around": 55}).status_code == 200
    with django_assert_max_num_queries(5):
        assert client.get(PROGRESS).status_code == 200


def test_an_unused_word_factory_does_not_leak_into_the_catalogue(client, member):
    WordFactory()
    assert client.get(LIST).json()["count"] == 0
