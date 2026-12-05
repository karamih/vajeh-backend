import pytest

from apps.embeddings.models import EmbeddingCallLog
from apps.embeddings.tests.factories import EmbeddingCallLogFactory

pytestmark = pytest.mark.django_db


def test_successful_call_log():
    log = EmbeddingCallLogFactory()
    assert log.success is True
    assert log.error == ""
    assert log.created_at is not None
    assert str(log) == "fake x1 ok"


def test_failed_call_log_keeps_error_text():
    log = EmbeddingCallLogFactory(
        success=False,
        error="timeout after 5s",
        context=EmbeddingCallLog.Context.ADMIN_SAVE,
    )
    log.refresh_from_db()
    assert log.success is False
    assert log.error == "timeout after 5s"
    assert str(log) == "fake x1 failed"
