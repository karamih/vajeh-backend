import pytest
from django.contrib.auth import get_user_model


@pytest.fixture(autouse=True)
def _fresh_embedder_registry():
    """Each test gets a new embedder instance (and so a clean `calls` list)."""
    from apps.embeddings import registry

    registry.reset_embedder()
    yield
    registry.reset_embedder()


@pytest.fixture(autouse=True)
def _clear_ranking_cache():
    """Loaded target indexes are cached per process; never let one test see another's."""
    from apps.ranking import service

    service.clear_index_cache()
    yield
    service.clear_index_cache()


@pytest.fixture
def fake_embedder():
    """The FakeEmbedder singleton the app will use; inspect `.calls` to count provider calls."""
    from apps.embeddings.registry import get_embedder

    return get_embedder()


@pytest.fixture
def superuser(db):
    return get_user_model().objects.create_superuser("admin@example.com", "admin-pass-12345")


@pytest.fixture
def staff_client(client, superuser):
    """Django test client logged in as a superuser (for admin tests)."""
    client.force_login(superuser)
    return client


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache: never let one test's requests count in another."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()
