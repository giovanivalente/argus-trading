from __future__ import annotations

import json
import logging

from argus.logging_setup import LOG_FILE, setup_logging


def test_writes_one_json_line_per_event(tmp_path):
    logger = setup_logging(log_dir=tmp_path)
    logger.info("test event", extra={"symbol": "EURUSD"})
    for handler in logger.handlers:
        handler.flush()

    content = (tmp_path / LOG_FILE).read_text(encoding="utf-8").strip().splitlines()

    assert len(content) == 1
    event = json.loads(content[0])
    assert event["level"] == "INFO"
    assert event["logger"] == "argus"
    assert event["msg"] == "test event"
    assert event["symbol"] == "EURUSD"
    assert "ts" in event


def test_setup_is_idempotent(tmp_path):
    logger = setup_logging(log_dir=tmp_path)
    count = len(logger.handlers)
    logger = setup_logging(log_dir=tmp_path)

    assert len(logger.handlers) == count


def test_default_level_is_info(tmp_path):
    logger = setup_logging(log_dir=tmp_path)

    assert logger.level == logging.INFO
