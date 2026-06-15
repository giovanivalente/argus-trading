from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "argus"
LOG_FILE = "argus.jsonl"

_CONFIGURED_FLAG = "_argus_configured"
MAX_BYTES = 5 * 1024 * 1024  # 5 MB por arquivo antes de rotacionar
BACKUP_COUNT = 3

_STANDARD_RECORD_FIELDS = frozenset(logging.makeLogRecord({}).__dict__.keys()) | {"message", "asctime", "taskName"}


class JsonlFormatter(logging.Formatter):
    """Serializa cada registro de log como uma linha JSON."""

    def format(self, record: logging.LogRecord) -> str:
        event = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # Campos extras passados via logger.info(msg, extra={...}).
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_FIELDS and not key.startswith("_"):
                event[key] = value
        if record.exc_info:
            event["exc"] = self.formatException(record.exc_info)
        return json.dumps(event, ensure_ascii=False)


def setup_logging(log_dir: str | Path = "logs", level: int = logging.INFO) -> logging.Logger:
    """Prepara o logger argus com saida em arquivo JSONL + console."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)

    if getattr(logger, _CONFIGURED_FLAG, False):
        return logger

    formatter = JsonlFormatter()

    directory = Path(log_dir)
    directory.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        directory / LOG_FILE,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    logger.propagate = False
    setattr(logger, _CONFIGURED_FLAG, True)
    return logger
