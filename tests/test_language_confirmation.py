"""Offline integration tests for the voice-language confirmation path."""

import base64
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.chat import ChatQueryRequest, _run_pipeline
from backend.main import app
from backend.services.sarvam_language import LANGUAGE_PROMPT, LanguageDetectionError


class LanguageConfirmationTests(unittest.TestCase):
    @patch("backend.api.chat.prepare_voice_input")
    @patch("backend.api.chat.localize_answer", side_effect=lambda answer, _language: answer)
    @patch("backend.agents.response_agent.run_response")
    @patch("backend.agents.retrieval_agent.run_retrieval")
    def test_confirmed_transcript_skips_a_second_speech_request(
        self,
        run_retrieval,
        run_response,
        _localize_answer,
        prepare_voice_input,
    ):
        run_retrieval.return_value = {"formatted_context": "source", "sources": []}
        run_response.return_value = {
            "answer": "Answer from retrieved evidence.",
            "citations": [],
            "disclaimer": "These are the clauses we found, not a complete review.",
            "model": "test-model",
        }
        request = ChatQueryRequest(
            confirmed_english_text="What is the minimum balance?",
            language="ta-IN",
        )

        result = _run_pipeline(request)

        prepare_voice_input.assert_not_called()
        run_retrieval.assert_called_once()
        self.assertEqual(result["answer"], "Answer from retrieved evidence.")
        self.assertEqual(result["language"], "ta-IN")

    def test_ambiguous_voice_then_selection_completes_without_second_speech_call(self):
        """Model the two HTTP requests the browser sends for the fallback."""
        with patch(
            "backend.api.chat.prepare_voice_input",
            side_effect=LanguageDetectionError(LANGUAGE_PROMPT, english_text="What is the minimum balance?"),
        ) as prepare_voice_input, patch(
            "backend.api.chat.localize_answer", side_effect=lambda answer, _language: answer
        ), patch(
            "backend.agents.retrieval_agent.run_retrieval",
            return_value={"formatted_context": "source", "sources": []},
        ), patch(
            "backend.agents.response_agent.run_response",
            return_value={
                "answer": "Answer from retrieved evidence.",
                "citations": [],
                "disclaimer": "These are the clauses we found, not a complete review.",
                "model": "test-model",
            },
        ):
            client = TestClient(app)
            initial = client.post(
                "/api/chat/query",
                json={"audio_base64": base64.b64encode(b"recording").decode("ascii")},
            )
            self.assertEqual(initial.status_code, 200)
            self.assertTrue(initial.json()["needs_language_selection"])
            self.assertEqual(initial.json()["pending_english_text"], "What is the minimum balance?")

            confirmed = client.post(
                "/api/chat/query",
                json={
                    "confirmed_english_text": initial.json()["pending_english_text"],
                    "language": "ta-IN",
                },
            )

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.json()["answer"], "Answer from retrieved evidence.")
        self.assertEqual(confirmed.json()["language"], "ta-IN")
        prepare_voice_input.assert_called_once()


if __name__ == "__main__":
    unittest.main()
