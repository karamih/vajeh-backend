import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def superuser(db):
    return get_user_model().objects.create_superuser("admin@example.com", "admin-pass-12345")


@pytest.fixture
def staff_client(client, superuser):
    """Django test client logged in as a superuser (for admin tests)."""
    client.force_login(superuser)
    return client
