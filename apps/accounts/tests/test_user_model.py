import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_create_user_normalizes_email():
    user = User.objects.create_user("  Alice@Example.COM ", "pw-12345-xyz")
    assert user.email == "alice@example.com"
    assert user.check_password("pw-12345-xyz")
    assert not user.is_staff
    assert not user.is_superuser


def test_create_user_requires_email():
    with pytest.raises(ValueError):
        User.objects.create_user("", "pw-12345-xyz")


def test_create_superuser_sets_flags():
    admin = User.objects.create_superuser("root@example.com", "pw-12345-xyz")
    assert admin.is_staff
    assert admin.is_superuser


def test_factory_creates_usable_user():
    user = UserFactory()
    assert user.pk
    assert user.check_password("test-pass-12345")


def test_email_unique_case_insensitive():
    User.objects.create_user("a@example.com", "pw-12345-xyz")
    with pytest.raises(IntegrityError):
        User.objects.create_user("A@EXAMPLE.com", "pw-12345-xyz")
