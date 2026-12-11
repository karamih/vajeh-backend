import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection

from apps.analytics.models import PuzzleStats
from apps.core.exceptions import SessionFinished
from apps.game.models import GameSession, Guess
from apps.game.services import give_up, submit_guess
from apps.game.tests.factories import StageSessionFactory
from apps.game.tests.helpers import build_world
from apps.players.tests.factories import PlayerFactory

pytestmark = pytest.mark.django_db(transaction=True)
Status = GameSession.Status


def run_concurrently(jobs):
    """Start all jobs at the same moment, each in its own thread (and database connection)."""
    barrier = threading.Barrier(len(jobs))

    def runner(job):
        try:
            barrier.wait(timeout=10)
            return job()
        finally:
            connection.close()  # threads open their own connection: close it or teardown hangs

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(runner, job) for job in jobs]
        return [future.result(timeout=60) for future in futures]


def tolerating_finished(call):
    def job():
        try:
            return call()
        except SessionFinished as exc:
            return exc

    return job


@pytest.fixture
def setup():
    world = build_world(3)
    player = PlayerFactory()
    session = StageSessionFactory(player=player, stage=world.stages[0])
    return world, player, session


def test_the_same_word_submitted_at_once_is_stored_once(setup):
    world, player, session = setup
    text = world.ref.words[5].text

    outcomes = run_concurrently([lambda: submit_guess(player, session.pk, text)] * 8)

    assert sum(1 for outcome in outcomes if not outcome.already_guessed) == 1
    assert Guess.objects.filter(session=session).count() == 1
    session.refresh_from_db()
    assert (session.guess_count, session.best_rank) == (1, 6)


def test_different_words_submitted_at_once_are_all_counted(setup):
    world, player, session = setup
    texts = [world.ref.words[k].text for k in range(1, 7)]

    jobs = [lambda text=text: submit_guess(player, session.pk, text) for text in texts]
    run_concurrently(jobs)

    session.refresh_from_db()
    assert session.guess_count == 6  # no lost update
    assert session.best_rank == 2
    indexes = sorted(
        Guess.objects.filter(session=session).values_list("index_in_session", flat=True)
    )
    assert indexes == [1, 2, 3, 4, 5, 6]


def test_a_win_racing_other_guesses_finishes_exactly_once(setup):
    world, player, session = setup
    target = world.ref.words[0].text
    jobs = [tolerating_finished(lambda: submit_guess(player, session.pk, target))]
    jobs += [
        tolerating_finished(
            lambda text=world.ref.words[k].text: submit_guess(player, session.pk, text)
        )
        for k in range(1, 6)
    ]

    run_concurrently(jobs)

    session.refresh_from_db()
    assert session.status == Status.WON
    assert Guess.objects.filter(session=session, is_win=True).count() == 1
    assert PuzzleStats.objects.get(stage=world.stages[0]).plays == 1


def test_simultaneous_give_ups_finish_once(setup):
    world, player, session = setup

    outcomes = run_concurrently([tolerating_finished(lambda: give_up(player, session.pk))] * 5)

    assert sum(1 for outcome in outcomes if not isinstance(outcome, SessionFinished)) == 1
    session.refresh_from_db()
    assert session.status == Status.GAVE_UP
    assert PuzzleStats.objects.get(stage=world.stages[0]).give_ups == 1
