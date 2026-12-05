import pytest

from apps.game.tests.factories import StageSessionFactory
from apps.players.tests.factories import PlayerBadgeFactory

pytestmark = pytest.mark.django_db


def test_badge_remembers_the_session_that_earned_it():
    session = StageSessionFactory()
    player_badge = PlayerBadgeFactory(player=session.player, session=session)
    assert list(session.awarded_badges.all()) == [player_badge]


def test_deleting_the_session_keeps_the_badge():
    session = StageSessionFactory()
    player_badge = PlayerBadgeFactory(player=session.player, session=session)
    session.delete()
    player_badge.refresh_from_db()
    assert player_badge.session is None
