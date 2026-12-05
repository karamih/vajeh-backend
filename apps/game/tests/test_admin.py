import pytest
from django.urls import reverse

from apps.game.models import GameSession
from apps.game.tests.factories import DailySessionFactory, GuessFactory, StageSessionFactory
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


def test_session_page_lists_guesses_in_order(staff_client):
    session = StageSessionFactory()
    GuessFactory(session=session, word=WordFactory(text="ocean"), rank=380)
    GuessFactory(session=session, word=WordFactory(text="river"), rank=5)
    response = staff_client.get(reverse("admin:game_gamesession_change", args=[session.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert content.index("ocean") < content.index("river")  # by guess index, not rank


def test_sessions_are_view_only(staff_client):
    session = StageSessionFactory()
    assert staff_client.get(reverse("admin:game_gamesession_add")).status_code == 403
    url = reverse("admin:game_gamesession_change", args=[session.pk])
    assert staff_client.post(url, {}).status_code == 403


def test_session_filters(staff_client):
    StageSessionFactory(status=GameSession.Status.WON)
    StageSessionFactory(status=GameSession.Status.IN_PROGRESS)
    DailySessionFactory(status=GameSession.Status.WON)
    url = reverse("admin:game_gamesession_changelist")

    won = staff_client.get(url, {"status__exact": "won"}).context["cl"].result_list
    assert len(won) == 2
    daily = staff_client.get(url, {"mode__exact": "daily"}).context["cl"].result_list
    assert len(daily) == 1


def test_session_search_by_target_word(staff_client):
    target = WordFactory(text="lighthouse")
    session = StageSessionFactory(word=target)
    StageSessionFactory()
    response = staff_client.get(reverse("admin:game_gamesession_changelist"), {"q": "lighthouse"})
    assert [s.pk for s in response.context["cl"].result_list] == [session.pk]
