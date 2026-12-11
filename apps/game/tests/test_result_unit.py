import pytest

from apps.core.exceptions import ResourceNotFound, SessionNotFinished
from apps.game.models import GameSession
from apps.game.result import build_result, rank_square, share_text
from apps.game.tests.factories import GuessFactory, StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db
Status = GameSession.Status


@pytest.mark.parametrize(
    ("rank", "square"),
    [
        (1, "🟨"),
        (2, "🟪"),
        (10, "🟪"),
        (11, "🟩"),
        (100, "🟩"),
        (101, "🟧"),
        (1000, "🟧"),
        (1001, "🟥"),
        (50_000, "🟥"),
    ],
)
def test_rank_bands(rank, square):
    assert rank_square(rank) == square


@pytest.fixture
def world():
    return build_world(3)


def add_row(session, index, rank, *, new_best=False, win=False, source="guess"):
    return GuessFactory(
        session=session,
        word=WordFactory(),
        index_in_session=index,
        rank=rank,
        is_new_best=new_best,
        is_win=win,
        source=source,
    )


def finished_session(world, player, status=Status.WON, **kwargs):
    return StageSessionFactory(
        player=player,
        stage=world.stages[0],
        status=status,
        stars=3 if status == Status.WON else None,
        **kwargs,
    )


def test_close_far_timeline_and_closest_are_computed_from_the_rows(world):
    player = PlayerFactory()
    session = finished_session(world, player, guess_count=5)
    add_row(session, 1, 5000, new_best=True)
    add_row(session, 2, 1001)
    add_row(session, 3, 1000, new_best=True)
    add_row(session, 4, 99, new_best=True)
    add_row(session, 5, 50, source="hint")  # a hint is not a guess and does not improve 99 here
    add_row(session, 6, 1, new_best=True, win=True)

    result = build_result(session, player)

    stats = result["stats"]
    assert (stats["close_guesses"], stats["far_guesses"]) == (3, 2)  # 1000, 99, 1 / 5000, 1001
    assert stats["best_rank_timeline"] == [5000, 1000, 99, 1]
    assert [item["rank"] for item in result["closest"]] == [99, 1000, 1001, 5000]  # no hint, no win


def test_closest_is_limited_to_five(world):
    player = PlayerFactory()
    session = finished_session(world, player)
    for index in range(1, 9):
        add_row(session, index, 100 + index)
    assert [item["rank"] for item in build_result(session, player)["closest"]] == [
        101,
        102,
        103,
        104,
        105,
    ]


def test_ties_are_ordered_by_guess_order(world):
    player = PlayerFactory()
    session = finished_session(world, player)
    first = add_row(session, 1, 40)
    second = add_row(session, 2, 40)
    words = [item["word"] for item in build_result(session, player)["closest"]]
    assert words == [first.word.text, second.word.text]


def test_a_session_without_rows_has_an_empty_analysis(world):
    player = PlayerFactory()
    session = finished_session(world, player, status=Status.GAVE_UP)
    result = build_result(session, player)
    assert result["stats"]["best_rank_timeline"] == []
    assert result["closest"] == []
    assert (result["stats"]["close_guesses"], result["stats"]["far_guesses"]) == (0, 0)


def test_an_unfinished_session_has_no_result(world):
    player = PlayerFactory()
    session = StageSessionFactory(player=player, stage=world.stages[0])
    with pytest.raises(SessionNotFinished) as raised:
        build_result(session, player)
    assert (raised.value.code, raised.value.http_status) == ("session_not_finished", 409)


def test_an_abandoned_session_has_no_result(world):
    player = PlayerFactory()
    session = finished_session(world, player, status=Status.ABANDONED)
    with pytest.raises(ResourceNotFound):
        build_result(session, player)


def test_the_share_text_for_a_single_guess_and_no_squares(world):
    player = PlayerFactory()
    session = finished_session(world, player, guess_count=1)
    assert share_text(session, []) == "Vajeh stage 1 ⭐⭐⭐ 1 guess"


def test_the_share_text_keeps_only_the_last_squares(world):
    player = PlayerFactory()
    session = finished_session(world, player, guess_count=40)
    timeline = [5000] * 20 + [1]
    lines = share_text(session, timeline).split("\n")
    assert lines[0] == "Vajeh stage 1 ⭐⭐⭐ 40 guesses"
    assert lines[1] == "🟥" * 14 + "🟨"
