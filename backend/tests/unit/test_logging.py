import json
import logging
import sys

from app.core.logging import JsonFormatter, configure_logging


def test_record_is_one_json_line_with_extra_fields() -> None:
    record = logging.makeLogRecord(
        {"name": "t", "levelname": "INFO", "msg": "a\n%s", "args": ("b",), "status": 200}
    )
    line = JsonFormatter().format(record)
    payload = json.loads(line)
    assert "\n" not in line
    assert payload["message"] == "a\nb"
    assert payload["status"] == 200
    assert payload["timestamp"].endswith("+00:00")


def test_exception_is_included() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.makeLogRecord({"msg": "failed", "exc_info": sys.exc_info()})
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))["exception"]


def test_uvicorn_access_log_is_silenced() -> None:
    configure_logging("INFO")
    assert not logging.getLogger("uvicorn.access").hasHandlers()
    assert logging.getLogger("uvicorn.error").hasHandlers()
