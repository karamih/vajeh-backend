import pytest

from apps.game.models import InvalidGuess
from apps.game.tests.factories import InvalidGuessFactory, StageSessionFactory

pytestmark = pytest.mark.django_db


def test_session_is_optional():
    invalid = InvalidGuessFactory()
    assert invalid.session is None
    assert invalid.reason == InvalidGuess.Reason.NOT_FOUND


def test_linked_to_a_session():
    session = StageSessionFactory()
    invalid = InvalidGuessFactory(
        session=session, player=session.player, reason=InvalidGuess.Reason.INVALID_FORMAT
    )
    assert list(session.invalid_guesses.all()) == [invalid]


def test_deleting_player_deletes_invalid_guesses():
    invalid = InvalidGuessFactory()
    invalid.player.delete()
    assert not InvalidGuess.objects.filter(pk=invalid.pk).exists()
