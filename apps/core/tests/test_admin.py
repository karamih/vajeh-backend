import pytest
from django.contrib import admin
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_admin_branding():
    assert admin.site.site_header == "Vajeh Admin"
    assert admin.site.site_title == "Vajeh Admin"


def test_admin_url_comes_from_settings(settings):
    assert reverse("admin:login") == f"/{settings.ADMIN_URL}login/"


def test_admin_login_page_loads(client):
    assert client.get(reverse("admin:login")).status_code == 200
