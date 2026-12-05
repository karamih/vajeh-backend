import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.analytics.tests.factories import (
    AnalyticsEventFactory,
    DailyPuzzleStatsFactory,
    WordStatsFactory,
)
from apps.embeddings.tests.factories import EmbeddingCallLogFactory
from apps.game.tests.factories import GuessFactory, InvalidGuessFactory, StageSessionFactory
from apps.players.tests.factories import PlayerBadgeFactory, PlayerFactory
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.ranking.tests.factories import TargetIndexFactory
from apps.words.tests.factories import (
    DictionaryVersionFactory,
    WordEmbeddingFactory,
    WordFactory,
)

pytestmark = pytest.mark.django_db

CASES = [
    ("accounts_user", UserFactory),
    ("words_word", WordFactory),
    ("words_wordembedding", WordEmbeddingFactory),
    ("words_dictionaryversion", DictionaryVersionFactory),
    ("embeddings_embeddingcalllog", EmbeddingCallLogFactory),
    ("puzzles_dailychallenge", DailyChallengeFactory),
    ("puzzles_stagelevel", StageLevelFactory),
    ("ranking_targetindex", TargetIndexFactory),
    ("players_player", PlayerFactory),
    ("players_playerbadge", PlayerBadgeFactory),
    ("game_gamesession", StageSessionFactory),
    ("game_guess", GuessFactory),
    ("game_invalidguess", InvalidGuessFactory),
    ("analytics_analyticsevent", AnalyticsEventFactory),
    ("analytics_wordstats", WordStatsFactory),
    ("analytics_puzzlestats", DailyPuzzleStatsFactory),
]


def query_count(client, url: str) -> int:
    with CaptureQueriesContext(connection) as context:
        response = client.get(url)
    assert response.status_code == 200
    return len(context)


@pytest.mark.parametrize(("name", "factory"), CASES, ids=[case[0] for case in CASES])
def test_changelist_query_count_does_not_grow_with_rows(staff_client, name, factory):
    url = reverse(f"admin:{name}_changelist")
    factory.create_batch(2)
    staff_client.get(url)  # warm-up: content types, permissions, session
    few = query_count(staff_client, url)
    factory.create_batch(8)
    many = query_count(staff_client, url)
    assert many == few
