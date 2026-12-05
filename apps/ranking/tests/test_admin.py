import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.ranking.tests.factories import TargetIndexFactory

pytestmark = pytest.mark.django_db


def test_pages_never_select_the_binary_columns(staff_client):
    index = TargetIndexFactory()
    urls = [
        reverse("admin:ranking_targetindex_changelist"),
        reverse("admin:ranking_targetindex_change", args=[index.pk]),
    ]
    for url in urls:
        with CaptureQueriesContext(connection) as context:
            response = staff_client.get(url)
        assert response.status_code == 200
        sql = " ".join(query["sql"] for query in context.captured_queries)
        assert '"word_ids"' not in sql
        assert '"sims"' not in sql


def test_target_indexes_are_view_only(staff_client):
    index = TargetIndexFactory()
    assert staff_client.get(reverse("admin:ranking_targetindex_add")).status_code == 403
    url = reverse("admin:ranking_targetindex_change", args=[index.pk])
    assert staff_client.post(url, {}).status_code == 403
