"""Offline checks for JSON log formatting and the request-id middleware."""

import json
import logging
import unittest

from fastapi.testclient import TestClient

from backend.main import app
from backend.utils.logger import JsonFormatter, request_id_var


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[logging.LogRecord] = []
        self.lines: list[str] = []

    def emit(self, record):
        # Format while the request's context (and request_id) is still active.
        self.records.append(record)
        self.lines.append(JsonFormatter().format(record))


class JsonFormatterTests(unittest.TestCase):
    def _record(self, **extra) -> logging.LogRecord:
        record = logging.LogRecord("backend.test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        for key, value in extra.items():
            setattr(record, key, value)
        return record

    def test_formats_one_json_line_with_core_fields_and_extras(self):
        line = JsonFormatter().format(self._record(retrieval_ms=12.5))
        self.assertNotIn("\n", line)
        entry = json.loads(line)
        self.assertEqual(entry["level"], "INFO")
        self.assertEqual(entry["logger"], "backend.test")
        self.assertEqual(entry["message"], "hello world")
        self.assertEqual(entry["retrieval_ms"], 12.5)
        self.assertIn("timestamp", entry)
        self.assertNotIn("request_id", entry)

    def test_includes_request_id_from_context(self):
        token = request_id_var.set("abc123")
        try:
            entry = json.loads(JsonFormatter().format(self._record()))
        finally:
            request_id_var.reset(token)
        self.assertEqual(entry["request_id"], "abc123")


class RequestIdMiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.handler = _ListHandler()
        self.logger = logging.getLogger("backend.main")
        self.logger.addHandler(self.handler)
        self.old_level = self.logger.level
        self.logger.setLevel(logging.INFO)

    def tearDown(self):
        self.logger.removeHandler(self.handler)
        self.logger.setLevel(self.old_level)

    def test_generates_request_id_and_logs_request(self):
        response = self.client.get("/")
        request_id = response.headers["X-Request-ID"]
        self.assertRegex(request_id, r"^[0-9a-f]{32}$")

        record = self.handler.records[-1]
        self.assertEqual((record.method, record.path, record.status), ("GET", "/", 200))
        self.assertIsInstance(record.duration_ms, float)
        entry = json.loads(self.handler.lines[-1])
        self.assertEqual(entry["request_id"], request_id)
        self.assertEqual(entry["status"], 200)

    def test_reuses_valid_incoming_request_id(self):
        response = self.client.get("/", headers={"X-Request-ID": "client-id-42"})
        self.assertEqual(response.headers["X-Request-ID"], "client-id-42")

    def test_replaces_unsafe_incoming_request_id(self):
        response = self.client.get("/", headers={"X-Request-ID": "bad id with spaces"})
        self.assertRegex(response.headers["X-Request-ID"], r"^[0-9a-f]{32}$")


if __name__ == "__main__":
    unittest.main()
