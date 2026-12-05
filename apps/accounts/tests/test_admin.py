import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
User = get_user_model()
PASSWORD = "long-unique-pass-9271"


def add_data(**overrides):
    data = {
        "email": "new.user@example.com",
        "name": "New User",
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    data.update(overrides)
    return data


def test_add_user_through_admin(staff_client):
    response = staff_client.post(reverse("admin:accounts_user_add"), add_data())
    assert response.status_code == 302
    user = User.objects.get(email="new.user@example.com")
    assert user.check_password(PASSWORD)
    assert user.is_staff is False


def test_mixed_case_email_is_lowercased_instead_of_rejected(staff_client):
    response = staff_client.post(
        reverse("admin:accounts_user_add"), add_data(email="Mixed.Case@Example.COM")
    )
    assert response.status_code == 302
    assert User.objects.filter(email="mixed.case@example.com").exists()


def test_duplicate_email_differing_by_case_is_rejected(staff_client):
    UserFactory(email="taken@example.com")
    response = staff_client.post(
        reverse("admin:accounts_user_add"), add_data(email="TAKEN@example.com")
    )
    assert response.status_code == 200
    assert "email" in response.context["adminform"].form.errors


def test_mismatched_passwords_are_rejected(staff_client):
    response = staff_client.post(
        reverse("admin:accounts_user_add"), add_data(password2="something-else-1234")
    )
    assert response.status_code == 200
    assert not User.objects.filter(email="new.user@example.com").exists()


def test_change_page_loads(staff_client):
    user = UserFactory()
    response = staff_client.get(reverse("admin:accounts_user_change", args=[user.pk]))
    assert response.status_code == 200
