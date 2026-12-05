import json
import logging
import sys

from apps.core.jsonlog import JsonFormatter, RequestIdFilter
from apps.core.middleware import request_id_var


def make_record(**kwargs):
    return logging.LogRecord(
        "vajeh.test", logging.INFO, __file__, 1, "hello %s", ("world",), **kwargs
    )


def test_formatter_outputs_json_with_expected_fields():
    record = make_record(exc_info=None)
    record.request_id = "rid-1234"
    data = json.loads(JsonFormatter().format(record))
    assert data["message"] == "hello world"
    assert data["level"] == "INFO"
    assert data["logger"] == "vajeh.test"
    assert data["request_id"] == "rid-1234"
    assert "ts" in data


def test_formatter_includes_exception_text():
    try:
        raise ValueError("boom")
    except ValueError:
        record = make_record(exc_info=sys.exc_info())
    data = json.loads(JsonFormatter().format(record))
    assert "ValueError" in data["exc_info"]


def test_filter_injects_current_request_id():
    token = request_id_var.set("ctx-request-id")
    try:
        record = make_record(exc_info=None)
        assert RequestIdFilter().filter(record) is True
        assert record.request_id == "ctx-request-id"
    finally:
        request_id_var.reset(token)
