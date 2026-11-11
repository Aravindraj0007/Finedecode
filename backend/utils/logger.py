# =============================================================================
# FinDecode - Centralized Logging
# =============================================================================
# configure_logging() is called once at application startup (backend/main.py).
# It sends every log record to stdout as one line of JSON, e.g.
#
#   {"timestamp": "2026-11-12T10:15:02.123+00:00", "level": "INFO",
#    "logger": "backend.api.chat", "message": "[chat] complete",
#    "request_id": "3f2a...", "retrieval_ms": 812.4}
#
# Modules keep using the standard `logging.getLogger(__name__)`; anything
# passed via `extra={...}` becomes an extra JSON field.  The request_id comes
# from a context variable set by the request middleware in backend/main.py.
#
# Only the standard library is used.
# =============================================================================

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

from config import settings

# Set per request by the middleware in backend/main.py; None outside requests.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes every LogRecord has; anything else on a record came from `extra=`.
_STANDARD_RECORD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """Format a log record as a single line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id:
            entry["request_id"] = request_id
        for key, value in vars(record).items():
            if key not in _STANDARD_RECORD_ATTRS and key not in entry:
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        # default=str keeps logging from failing on non-JSON values.
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(level: str | None = None) -> None:
    """Send all application logs to stdout as JSON lines.

    Safe to call more than once: the handler it installs is replaced, not
    duplicated.  Uvicorn's own loggers keep their handlers.
    """
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_findecode", False):
            root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler._findecode = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(getattr(logging, (level or settings.LOG_LEVEL).upper(), logging.INFO))


def get_logger(name: str) -> logging.Logger:
    """Return a standard logger; output format is set by configure_logging()."""
    return logging.getLogger(name)
