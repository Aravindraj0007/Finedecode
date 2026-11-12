"""Offline checks for chat stage timings and generic error details."""

import logging
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.language.sarvam import SarvamLanguageError
from backend.main import app

RESPONSE = {
    "answer": "Answer from retrieved evidence.",
    "citations": [],
    "disclaimer": "This is based on the quoted pages only and may not be the full or latest rule. Confirm with your bank before acting.",
    "model": "test-model",
}


class ChatTimingsAndErrorsTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_successful_query_reports_stage_timings(self):
        with patch("backend.api.chat.localize_answer", side_effect=lambda answer, _language: answer), patch(
            "backend.retrieval.search.run_retrieval",
            return_value={"formatted_context": "source", "sources": []},
        ), patch("backend.generation.answer.run_response", return_value=RESPONSE), self.assertLogs(
            "backend.api.chat", level=logging.INFO
        ) as logs:
            response = self.client.post("/api/chat/query", json={"query": "What is the minimum balance?"})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["answer"], RESPONSE["answer"])
        for stage in ("translation", "retrieval", "generation", "localisation", "total"):
            self.assertIn(stage, body["timings_ms"])

        summary = [record for record in logs.records if record.getMessage() == "[chat] complete"][-1]
        self.assertIsInstance(summary.retrieval_ms, float)
        self.assertIsInstance(summary.generation_ms, float)

    def test_sarvam_failure_returns_generic_detail(self):
        error = SarvamLanguageError("Sarvam AI is not configured. Set SARVAM_API_KEY in the local .env file.")
        with patch("backend.api.chat.prepare_text_input", side_effect=error):
            response = self.client.post("/api/chat/query", json={"query": "ब्याज दर क्या है?"})

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "Hindi/Tamil translation is unavailable right now. Please try again, or ask in English.")
        self.assertNotIn("SARVAM_API_KEY", response.text)


if __name__ == "__main__":
    unittest.main()
